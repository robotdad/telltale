"""Gated, reproducible neural comparison on a reviewed and frozen cohort.

Training never scores the final test. Each epoch pairs every training human
passage with one generated counterpart, rotating available generator families.
"""
from prose_detector.common.paths import source_path
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import random
import time
import unicodedata

os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
os.environ['USE_HUB_KERNELS'] = '0'
from prose_detector.common.storage import ROOT, check

def normalized_window(text, words=150):
    text = unicodedata.normalize('NFKC', text).translate(str.maketrans({'“':'"','”':'"','‘':"'",'’':"'",'—':'-','–':'-','\u00ad':''}))
    tokens = text.split()
    if words is not None and words < 1:
        raise ValueError('Word window must be positive, or None for the full passage')
    if not tokens or (words is not None and len(tokens) < words):
        raise ValueError('Unscorable short text must be recorded before freezing')
    return ' '.join(tokens[:words]).rstrip('.,;:!?"\'()-')

def input_policy(window_words=None, max_tokens=4096):
    if window_words is not None and (not isinstance(window_words, int) or window_words < 1):
        raise ValueError('window_words must be positive or None for full passages')
    if not isinstance(max_tokens, int) or max_tokens < 1:
        raise ValueError('max_tokens must be positive')
    return {'version':1, 'window_words':window_words, 'max_tokens':max_tokens,
        'overflow':'error', 'normalization':'NFKC typography and whitespace; terminal punctuation stripped'}

def policy_from_receipt(receipt):
    policy = receipt.get('input_policy')
    if policy is None:
        # Legacy runs explicitly used a 150-word window and a 384-token budget.
        return input_policy(receipt.get('window_words',150), receipt.get('max_tokens') or 384)
    expected = input_policy(policy['window_words'], policy['max_tokens'])
    if policy != expected:
        raise ValueError('Unsupported checkpoint input policy')
    return expected

def require_token_lengths(lengths, limit, arm_name):
    if not lengths or any(n <= 0 for n in lengths):
        raise ValueError('Empty tokenized input')
    if max(lengths) > limit:
        raise ValueError(f'{arm_name} input has {max(lengths)} tokens, exceeding supported budget {limit}; '
            'no text was truncated. Increase a supported budget or use an explicitly evaluated chunking arm.')

def load_manifest(path):
    if not __debug__:
        raise RuntimeError('Do not disable dataset integrity assertions with Python optimization flags')
    manifest = json.loads(path.read_text(encoding='utf-8'))
    if not manifest.get('ready_for_training'):
        raise ValueError('Corpus/generation review gate is not complete')
    rows_path = path.parent / manifest['rows_file']
    assert hashlib.sha256(rows_path.read_bytes()).hexdigest() == manifest['rows_sha256']
    rows = [json.loads(line) for line in rows_path.read_text(encoding='utf-8').splitlines()]
    humans = {r['id']:r for r in rows if r['label'] == 0}
    assert len(humans) >= 2000, 'Substantive study requires the planned human cohort'
    assert len({r['id'] for r in rows}) == len(rows)
    groups = {}; hashes = {}
    for row in rows:
        assert row['review']['accepted'] is True
        assert row['split'] in {'train','development','calibration','test','source_holdout'}
        for group in row['leakage_groups']:
            if group in groups:
                assert groups[group] == row['split'], f'Group crosses splits: {group}'
            groups[group] = row['split']
        text_hash = hashlib.sha256(normalized_window(row['text']).encode()).hexdigest()
        if text_hash in hashes:
            assert hashes[text_hash] == row['split'], 'Identical normalized texts cross splits'
        hashes[text_hash] = row['split']
        if row['label'] == 1:
            parent = humans[row['parent_id']]
            assert row['split'] == parent['split']
            assert set(parent['leakage_groups']).issubset(row['leakage_groups'])
            if row['split'] == 'train':
                assert row['generator_family'] not in manifest['held_out_generator_families']
        else:
            assert row['label'] == 0
    return manifest, rows

def epoch_rows(rows, epoch, seed):
    humans = sorted((r for r in rows if r['split']=='train' and r['label']==0), key=lambda r:r['id'])
    generated = defaultdict(list)
    for r in rows:
        if r['split']=='train' and r['label']==1:
            generated[r['parent_id']].append(r)
    selected = []
    for human in humans:
        alternatives = sorted(generated[human['id']], key=lambda r:(r['generator_family'],r['id']))
        if not alternatives:
            raise ValueError('Human training passage has no matched generation')
        selected.extend([human,alternatives[epoch % len(alternatives)]])
    random.Random(seed+epoch).shuffle(selected)
    return selected

class ModelArm:
    def __init__(self, name, window_words=None, max_tokens=4096):
        import torch
        self.name = name
        self.input_policy = input_policy(window_words, max_tokens)
        self.token_limit = max_tokens
        self.tokenizer = None
        if name == 'encoder':
            from transformers import AutoTokenizer, AutoModelForSequenceClassification
            path = ROOT/'cache/huggingface/hub/models--answerdotai--ModernBERT-base/snapshots/8949b909ec900327062f0ebf497f51aef5e6f0c8'
            self.tokenizer = AutoTokenizer.from_pretrained(path,local_files_only=True)
            self.model = AutoModelForSequenceClassification.from_pretrained(path,num_labels=2,local_files_only=True,
                use_kernels=False,attn_implementation='sdpa')
            self.model.activation_checkpointing_enable()
        elif name == 'decoder':
            from prose_detector.models.decoder_classifier import DecoderClassifier
            from transformers import AutoTokenizer
            path = ROOT/'models/qwen3.5-2b'
            self.tokenizer = AutoTokenizer.from_pretrained(path,local_files_only=True)
            self.model = DecoderClassifier(path)
        else:
            from gliner2 import AutoExtractor
            from gliner2.processor import SamplingConfig
            path = ROOT/'models/gliner2.5-decide'
            self.model = AutoExtractor.from_pretrained(str(path),local_files_only=True)
            self.model.processor.sampling_config = SamplingConfig(
                remove_classification_prob=0.0, shuffle_classification_labels=False,
                remove_classification_label_prob=0.0, synthetic_label_prob=0.0,
                include_true_label_prob=1.0)
        config = json.loads((path/'config.json').read_text(encoding='utf-8'))
        config = config.get('encoder_config',config) if name == 'decision' else config.get('text_config',config)
        positional_limit = config.get('max_position_embeddings')
        if positional_limit:
            self.token_limit = min(self.token_limit, positional_limit)
        self.model.to('cuda')

    def texts(self, rows):
        return [normalized_window(r['text'], self.input_policy['window_words']) for r in rows]

    def tokenize(self, texts):
        # Measure the complete encoded input, including special tokens, before
        # allocating padded tensors. Never let tokenizer defaults truncate it.
        encoded = self.tokenizer(texts, padding=False, truncation=False)
        require_token_lengths([len(ids) for ids in encoded['input_ids']],self.token_limit,self.name)
        return self.tokenizer.pad(encoded,padding=True,return_tensors='pt').to('cuda')

    def decision_batch(self, texts, rows, labels):
        from gliner2.training import create_classification_example, ExtractorDataset, ExtractorCollator
        examples = [create_classification_example(t,'authorship',labels,'machine' if r['label'] else 'human') for t,r in zip(texts,rows)]
        dataset = ExtractorDataset(examples,shuffle=False,validate=True)
        batch = ExtractorCollator(self.model.processor,is_training=True,max_len=None)([dataset[i] for i in range(len(rows))])
        if len(batch.original_lengths) != len(rows):
            raise RuntimeError('Native decision preprocessing skipped examples')
        require_token_lengths(batch.original_lengths,self.token_limit,self.name)
        return batch

    def batch_loss(self, rows, flip_labels=False):
        import torch
        texts = self.texts(rows)
        if self.name == 'decision':
            labels = ['human','machine'][::-1] if flip_labels else ['human','machine']
            batch = self.decision_batch(texts,rows,labels)
            result = self.model(batch)
            if result.get('batch_size') != len(rows):
                raise RuntimeError('Native decision model skipped training examples')
            return result['total_loss'] / len(rows)
        inputs = self.tokenize(texts)
        labels = torch.tensor([r['label'] for r in rows],device='cuda')
        if self.name == 'encoder':
            return self.model(**inputs,labels=labels).loss
        logits = self.model(input_ids=inputs['input_ids'],attention_mask=inputs['attention_mask'])
        return torch.nn.functional.cross_entropy(logits,labels)

    def score(self, rows, flip_labels=False):
        import torch
        texts = self.texts(rows)
        if self.name == 'decision':
            labels = ['human','machine'][::-1] if flip_labels else ['human','machine']
            # The native classifier adds schema tokens; measure that complete
            # encoding, rather than estimating from whitespace word counts.
            schema = self.model._classification_schema({'authorship':labels})
            batch = self.model.processor.collate_fn_inference([(text,schema) for text in texts],max_len=None,error_policy='raise')
            require_token_lengths(batch.original_lengths,self.token_limit,self.name)
            if len(batch.original_lengths) != len(rows):
                raise RuntimeError('Native decision preprocessing skipped examples')
            results = self.model.batch_classify_text(texts,{'authorship':labels},batch_size=len(rows),include_confidence=True,max_len=None)
            # Native single-label classification uses two-way softmax. The
            # non-winning probability is exactly 1 minus the winning one.
            return [float(r['authorship']['confidence']) if r['authorship']['label']=='machine'
                    else 1-float(r['authorship']['confidence']) for r in results]
        inputs = self.tokenize(texts)
        if self.name == 'encoder':
            logits = self.model(**inputs).logits
        else:
            logits = self.model(input_ids=inputs['input_ids'],attention_mask=inputs['attention_mask'])
        return logits.float().softmax(-1)[:,1].cpu().tolist()

    def save(self,path):
        from safetensors.torch import save_file
        path.mkdir()
        if self.name == 'decoder':
            self.model.backbone.save_pretrained(path/'adapter',safe_serialization=True)
            save_file({k:v.detach().cpu().contiguous() for k,v in self.model.head.state_dict().items()},str(path/'head.safetensors'))
        else:
            self.model.save_pretrained(str(path),safe_serialization=True)

    def restore(self,path):
        from safetensors.torch import load_file
        if self.name == 'decoder':
            from peft import set_peft_model_state_dict, get_peft_model_state_dict
            saved = load_file(str(path/'adapter/adapter_model.safetensors'))
            expected = get_peft_model_state_dict(self.model.backbone)
            if set(saved) != set(expected) or any(saved[k].shape != expected[k].shape for k in expected):
                raise ValueError('Adapter checkpoint keys or shapes do not match the configured classifier')
            result = set_peft_model_state_dict(self.model.backbone,saved)
            if result.unexpected_keys or any('lora_' in key for key in result.missing_keys):
                raise ValueError('Incomplete adapter restore')
            self.model.head.load_state_dict(load_file(str(path/'head.safetensors')),strict=True)
        else:
            self.model.load_state_dict(load_file(str(path/'model.safetensors')),strict=True)

def train(args):
    import torch
    manifest,rows = load_manifest(args.manifest)
    check({'encoder':700,'decision':2100,'decoder':80}[args.arm]*1024**2)
    out = args.output
    out.mkdir(parents=True,exist_ok=False)
    torch.manual_seed(args.seed)
    random.seed(args.seed)
    arm = ModelArm(args.arm, args.window_words or None, args.max_tokens)
    trainable = [p for p in arm.model.parameters() if p.requires_grad]
    if args.arm=='decoder' and args.head_learning_rate is not None:
        head=list(arm.model.head.parameters());head_ids={id(p) for p in head}
        optimizer=torch.optim.AdamW([{'params':[p for p in trainable if id(p) not in head_ids],'lr':args.learning_rate},
            {'params':head,'lr':args.head_learning_rate}],weight_decay=.01)
    else:optimizer = torch.optim.AdamW(trainable,lr=args.learning_rate,weight_decay=.01)
    receipt = {'arm':args.arm,'manifest_sha256':hashlib.sha256(args.manifest.read_bytes()).hexdigest(),
        'trainer_source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'implementation_sha256':{name:hashlib.sha256(source_path(name).read_bytes()).hexdigest()
            for name in ['train_study.py','decoder_classifier.py']},
        'torch_version':torch.__version__,'cuda_version':torch.version.cuda,
        'gpu':torch.cuda.get_device_name(),
        'trainable_parameters':sum(p.numel() for p in trainable),
        'base_model':{'encoder':{'id':'answerdotai/ModernBERT-base','revision':'8949b909ec900327062f0ebf497f51aef5e6f0c8'},
            'decoder':{'id':'Qwen/Qwen3.5-2B','revision':'15852e8c16360a2fea060d615a32b45270f8a8fc'},
            'decision':{'id':'fastino/GLiNER2.5-Decide','revision':'9d1bfb848cd16d93ee56ccbc59cd92bf0f284d90'}}[args.arm],
        'rows_sha256':manifest['rows_sha256'],'seed':args.seed,'epochs':args.epochs,
        'learning_rate':args.learning_rate,'head_learning_rate':args.head_learning_rate,'batch_size':args.batch_size,'window_words':arm.input_policy['window_words'],
        'max_tokens':args.max_tokens, 'input_policy':arm.input_policy, 'effective_token_limit':arm.token_limit,
        'decision_input_policy':'Native schema encoding, no word truncation; reject inputs beyond configured positional/token limit' if args.arm=='decision' else None,
        'decision_label_policy':'Both labels retained; no synthetic labels; explicit alternating order; mean per-example loss' if args.arm=='decision' else None,
        'python_random_seed':args.seed,'epoch_exposure':[],'test_scored':False,'complete':False}
    start = time.perf_counter()
    (out/'training-receipt.json').write_text(json.dumps(receipt,indent=2))
    for epoch in range(args.epochs):
        sample = epoch_rows(rows,epoch,args.seed)
        receipt['epoch_exposure'].append({'epoch':epoch,'rows':len(sample),
            'ordered_ids_sha256':hashlib.sha256('\n'.join(r['id'] for r in sample).encode()).hexdigest()})
        arm.model.train()
        total = 0
        for step,offset in enumerate(range(0,len(sample),args.batch_size)):
            optimizer.zero_grad(set_to_none=True)
            with torch.autocast('cuda',dtype=torch.bfloat16):
                loss = arm.batch_loss(sample[offset:offset+args.batch_size],flip_labels=bool((step+epoch)%2))
            if not bool(torch.isfinite(loss)):
                raise RuntimeError('Nonfinite training loss')
            loss.backward()
            torch.nn.utils.clip_grad_norm_(trainable,1.0,error_if_nonfinite=True)
            optimizer.step()
            total += float(loss.detach())
            if step%25==0:
                print(json.dumps({'epoch':epoch,'batch':step,'loss':float(loss.detach()),'elapsed_seconds':time.perf_counter()-start}),flush=True)
        receipt.setdefault('epoch_mean_loss',[]).append(total/(step+1))
        (out/'training-receipt.json').write_text(json.dumps(receipt,indent=2))
    arm.save(out/'checkpoint')
    arm.model.eval()
    reference = sample[:2]
    with torch.inference_mode(), torch.autocast('cuda',dtype=torch.bfloat16):
        reference_scores = arm.score(reference)
    receipt['checkpoint_reference'] = {'ids':[r['id'] for r in reference], 'scores':reference_scores,
        'purpose':'Train-only examples for numerical verification after loading a fresh model; not evaluation'}
    receipt['checkpoint_files']={str(p.relative_to(out/'checkpoint')):file_sha(p) for p in (out/'checkpoint').rglob('*') if p.is_file()}
    receipt.update(complete=True,elapsed_seconds=time.perf_counter()-start,peak_cuda_bytes=torch.cuda.max_memory_allocated())
    (out/'training-receipt.json').write_text(json.dumps(receipt,indent=2))
    print(json.dumps(receipt,indent=2))

def file_sha(path):
    digest=hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda:stream.read(8*1024**2),b''):digest.update(block)
    return digest.hexdigest()


def verify_restored_scores(arm, rows, receipt):
    import math
    import torch
    if arm.input_policy != policy_from_receipt(receipt):
        raise ValueError('Restored model input policy differs from training')
    reference = receipt['checkpoint_reference']
    by_id = {r['id']:r for r in rows}
    selected = [by_id[key] for key in reference['ids']]
    if any(r['split'] != 'train' for r in selected):
        raise ValueError('Checkpoint verification must use training examples only')
    with torch.inference_mode(), torch.autocast('cuda',dtype=torch.bfloat16):
        actual = arm.score(selected)
    differences = [abs(a-b) for a,b in zip(actual,reference['scores'])]
    if len(actual) != len(reference['scores']) or any(not math.isfinite(d) or d>1e-4 for d in differences):
        raise ValueError('Fresh checkpoint predictions differ from pre-reload reference')
    return {'maximum_absolute_difference':max(differences), 'tolerance':1e-4, 'train_only':True}

if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--arm',choices=['encoder','decoder','decision'],required=True)
    p.add_argument('--epochs',type=int,default=2)
    p.add_argument('--batch-size',type=int,default=2)
    p.add_argument('--learning-rate',type=float,default=2e-5)
    p.add_argument('--head-learning-rate',type=float)
    p.add_argument('--seed',type=int,default=42)
    p.add_argument('--window-words',type=int,default=0,help='0 preserves the full prepared passage; positive values select an explicit word window')
    p.add_argument('--max-tokens',type=int,default=4096,help='Reject over-budget input; never silently truncate')
    train(p.parse_args())
