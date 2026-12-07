"""Local safe-format adapter for the bundled Telltale document scanner."""
import torch
from transformers import AutoTokenizer, AutoModelForTokenClassification
from .token_scanner import token_words


class HubTokenAdapter:
    def __init__(self, spec):
        self.spec = spec
        self.device = spec.get('device', 'cuda')
        if self.device != 'cuda':
            raise ValueError('The released document operating point is qualified for CUDA/BF16 only')
        torch.set_num_threads(8)
        self.tokenizer = AutoTokenizer.from_pretrained(spec['model_directory'], local_files_only=True, trust_remote_code=True)
        self.model = AutoModelForTokenClassification.from_pretrained(
            spec['model_directory'], trust_remote_code=True, local_files_only=True,
            dtype=torch.float32, attn_implementation='sdpa').to(self.device).eval()

    def predict_words(self, texts):
        result = []
        batch_size = self.spec.get('batch_size', 8)
        for start in range(0, len(texts), batch_size):
            selected = texts[start:start + batch_size]
            encoded = self.tokenizer(selected, padding=True, truncation=False,
                                     return_offsets_mapping=True, return_tensors='pt')
            offsets = encoded.pop('offset_mapping').tolist()
            if encoded['input_ids'].shape[1] > 7999:
                raise ValueError('Token evidence exceeds retained context; no silent truncation')
            with torch.inference_mode(), torch.autocast('cuda', dtype=torch.bfloat16):
                logits = self.model(**encoded.to(self.device)).logits.float().cpu()
            probabilities = logits.double().softmax(-1)[:, :, 1].tolist()
            result += [token_words(text, off, score) for text, off, score in zip(selected, offsets, probabilities)]
        return result

    def close(self):
        del self.model
        torch.cuda.empty_cache()
