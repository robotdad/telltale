"""Synthetic-only parity of original, safe-format and bundled document inference."""
import gc
import importlib
from pathlib import Path
import sys
import time


def synthetic_inputs():
    sentence = ('The caretaker opened the community workshop after breakfast. '
                'She checked the tools and laid fresh paper beside the window. '
                'A neighbor brought a chair with a loose leg, and together they inspected the joint. ')
    def words(n):
        return ' '.join((sentence * 40).split()[:n])
    return [words(n) for n in (180, 200, 219, 240, 400, 500, 75)] + [
        '###\n\n' + words(200).replace('neighbor', 'café-neighbor').replace('window.', 'window. 😀\n')]


def verify_parity(root, spec):
    import torch
    from safetensors.torch import load_file
    from transformers import AutoTokenizer, AutoModelForTokenClassification
    from prose_detector.backend.token_adapter import create_model, predict_words
    from prose_detector.models.encoder_input import canonical_text
    from prose_detector.backend.registry import Registry
    from prose_detector.backend.service import DetectorBackend

    started = time.monotonic()
    root = Path(root)
    torch.set_num_threads(8)
    torch.cuda.reset_peak_memory_stats()
    raw = torch.load(spec['checkpoint'], map_location='cpu', weights_only=True)
    saved = load_file(root / 'model.safetensors')
    if raw.keys() != saved.keys() or any(not torch.equal(raw[k], saved[k]) for k in raw):
        raise ValueError('Export changed tensor keys or values')
    tensor_count = len(raw)
    del raw, saved
    texts = synthetic_inputs()
    canonical = [canonical_text(t) for t in texts]
    tokenizer = AutoTokenizer.from_pretrained(spec['backbone'], revision=spec['revision'],
                                             cache_dir=spec['cache_dir'], local_files_only=True)
    export_tokenizer = AutoTokenizer.from_pretrained(root, local_files_only=True, trust_remote_code=True)
    for batch in (canonical, canonical[:1]):
        if tokenizer(batch, return_offsets_mapping=True) != export_tokenizer(batch, return_offsets_mapping=True):
            raise ValueError('Tokenizer IDs/offsets changed')
    model = create_model(spec).cuda().eval()
    with torch.inference_mode(), torch.autocast('cuda', dtype=torch.bfloat16):
        encoded = tokenizer(canonical, padding=True, truncation=False, return_tensors='pt').to('cuda')
        original_logits = model(**encoded).float().cpu()
    original_words = predict_words(model, tokenizer, canonical, batch_size=8)
    del model
    gc.collect(); torch.cuda.empty_cache()
    loaded = AutoModelForTokenClassification.from_pretrained(root, trust_remote_code=True,
        local_files_only=True, dtype=torch.float32, attn_implementation='sdpa').cuda().eval()
    with torch.inference_mode(), torch.autocast('cuda', dtype=torch.bfloat16):
        exported_logits = loaded(**encoded).logits.float().cpu()
    if not torch.equal(original_logits, exported_logits):
        raise ValueError('Same-batch CUDA/BF16 logits differ')
    del loaded, encoded
    gc.collect(); torch.cuda.empty_cache()
    sys.path.insert(0, str(root))
    runtime = importlib.import_module('telltale_runtime')
    exported_backend = runtime.load_detector(root)
    exported_words, _ = exported_backend.predict_words(spec['id'], canonical)
    maximum = max(abs(a-b) for before, after in zip(original_words, exported_words)
                  for a, b in zip(before, after))
    if maximum != 0 or any(len(a) != len(b) for a, b in zip(original_words, exported_words)):
        raise ValueError('Same-batch word evidence differs')
    exported_backend.close()
    del exported_backend
    gc.collect(); torch.cuda.empty_cache()

    # Independently drive each scanner with identical requests/call ordering.
    # These calls deliberately do not reuse the eight-input prefill above.
    reference = DetectorBackend(Registry(dict(schema_version=1, models=[spec])))
    original_results = []
    for text in texts:
        original_results.append(reference.analyze(dict(text=text, model_ids=[spec['id']], window_words=200))['results'][spec['id']])
    reference.close(); del reference
    gc.collect(); torch.cuda.empty_cache()
    exported_backend = runtime.load_detector(root)
    comparisons = []
    for i, (text, expected) in enumerate(zip(texts, original_results)):
        actual = exported_backend.analyze(dict(text=text, model_ids=[spec['id']], window_words=200))['results'][spec['id']]
        for key in ('status','document_score','flagged','threshold','highlights','windows','canonical_words','scored_words','probability_ai','document_classification'):
            if actual.get(key) != expected.get(key):
                raise ValueError('Document replay differs at synthetic case ' + str(i) + ', field ' + key)
        comparisons.append({'case':i, 'words':len(text.split()), 'status':actual['status'],
                            'flagged':actual['flagged'], 'document_score':actual['document_score'],
                            'matching_coordinates_and_scores':True})
    exported_backend.close(); del exported_backend
    gc.collect(); torch.cuda.empty_cache()
    return dict(passed=True, tensor_count=tensor_count, tensor_values_bitwise_identical=True,
                tokenizer_ids_and_offsets_identical=True, logit_max_absolute_difference=0,
                word_max_absolute_difference=maximum, identical_execution_geometry=True,
                synthetic_cases=comparisons, document_scores_and_highlights_identical=True,
                precision='FP32 weights, CUDA/BF16 logits, CPU float64 softmax; SDPA; same batching/padding',
                no_claim_of_cross_batch_or_cross_hardware_identity=True,
                trained_model_accuracy_not_reassessed=True, elapsed_seconds=round(time.monotonic()-started,3),
                peak_torch_cuda_allocated_bytes=torch.cuda.max_memory_allocated(),
                host_peak_rss_kib=__import__('resource').getrusage(__import__('resource').RUSAGE_SELF).ru_maxrss)
