"""Telltale's retained Ettin encoder plus a direct two-class linear token head.

The stock ModernBert token classifier has an additional nonlinear prediction
head. This class deliberately preserves the trained architecture instead.
"""
import torch
from transformers import ModernBertConfig
from transformers.modeling_outputs import TokenClassifierOutput
from transformers.models.modernbert.modeling_modernbert import ModernBertModel, ModernBertPreTrainedModel


class TelltaleConfig(ModernBertConfig):
    model_type = 'telltale_ettin'


class TelltaleForTokenClassification(ModernBertPreTrainedModel):
    config_class = TelltaleConfig
    base_model_prefix = 'encoder'

    def __init__(self, config):
        super().__init__(config)
        if config.num_labels != 2:
            raise ValueError('The retained Telltale checkpoint has two labels')
        self.encoder = ModernBertModel(config)
        self.token_head = torch.nn.Linear(config.hidden_size, 2)
        self.post_init()

    def forward(self, input_ids=None, attention_mask=None, position_ids=None,
                inputs_embeds=None, labels=None, **kwargs):
        output = self.encoder(input_ids=input_ids, attention_mask=attention_mask,
                              position_ids=position_ids, inputs_embeds=inputs_embeds, **kwargs)
        logits = self.token_head(output.last_hidden_state)
        loss = None
        if labels is not None:
            loss = torch.nn.functional.cross_entropy(logits.reshape(-1, 2), labels.reshape(-1))
        return TokenClassifierOutput(loss=loss, logits=logits,
                                     hidden_states=output.hidden_states, attentions=output.attentions)


TelltaleConfig.register_for_auto_class('AutoConfig')
TelltaleForTokenClassification.register_for_auto_class('AutoModelForTokenClassification')
