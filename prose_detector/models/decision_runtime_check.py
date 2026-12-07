"""Exercise local decision-model inference; deliberately not a detector evaluation."""
import os
os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
os.environ['USE_HUB_KERNELS'] = '0'
import json
import torch
from gliner2 import AutoExtractor
from prose_detector.common.storage import ROOT
from gliner2.training import ExtractorDataset, ExtractorCollator, create_classification_example

if __name__ == '__main__':
    model = AutoExtractor.from_pretrained(str(ROOT/'models/gliner2.5-decide'), local_files_only=True).to('cuda')
    model.eval()
    with torch.inference_mode():
        result = model.classify_text('Please cancel my subscription.',
            {'intent': ['cancel_subscription', 'request_refund']}, include_confidence=True)
    model.train()
    examples = [create_classification_example('Please cancel my subscription.', 'intent',
        ['cancel_subscription','request_refund'], 'cancel_subscription')]
    dataset = ExtractorDataset(examples, shuffle=False, validate=True)
    batch = ExtractorCollator(model.processor, is_training=True)([dataset[0]])
    parameter = next(p for n,p in model.named_parameters() if p.requires_grad and 'word_embeddings.weight' in n)
    before = parameter.detach().clone()
    optimizer = torch.optim.SGD(model.parameters(), lr=1e-3)
    with torch.autocast('cuda', dtype=torch.bfloat16):
        loss = model(batch)['total_loss']
    assert torch.isfinite(loss)
    loss.backward()
    assert parameter.grad is not None and torch.isfinite(parameter.grad).all()
    optimizer.step()
    assert bool((before != parameter.detach()).any())
    receipt = {'purpose': 'Native decision-model API validation only; not authorship evaluation',
        'model': 'fastino/GLiNER2.5-Decide', 'revision': '9d1bfb848cd16d93ee56ccbc59cd92bf0f284d90',
        'result': result, 'native_supervised_update_passed': True,
        'saved_trained_model': False, 'gpu': torch.cuda.get_device_name(),
        'peak_allocated_bytes': torch.cuda.max_memory_allocated()}
    out = ROOT/'experiments/neural-runtime'
    out.mkdir(parents=True, exist_ok=True)
    (out/'decision-check.json').write_text(json.dumps(receipt, indent=2))
    print(json.dumps(receipt, indent=2))
