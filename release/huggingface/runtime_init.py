"""Standalone Telltale document scoring using only this reviewed model bundle."""
import json
from pathlib import Path
from .registry import Registry
from .service import DetectorBackend


def load_detector(model_directory, *, batch_size=8):
    directory = Path(model_directory).resolve()
    settings = json.loads((directory / 'telltale.json').read_text(encoding='utf-8'))
    spec = dict(id=settings['model_id'], backbone=settings['base_model'],
                revision=settings['base_revision'], run=settings['run'],
                adapter='telltale_runtime.adapter:HubTokenAdapter',
                model_directory=str(directory), batch_size=batch_size, device='cuda',
                cutoff=settings['cutoff'], output_type='token_evidence',
                input_policy=settings['input_policy'], train_words=200)
    if settings.get('release_version'):
        spec.update(release_version=settings['release_version'],display_name=settings['display_name'],default=True)
    return DetectorBackend(Registry(dict(schema_version=1, models=[spec])))
