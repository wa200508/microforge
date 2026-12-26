"""Validate directory-only inspection and the committed structural observations."""
import io
import json
from pathlib import Path
import struct
import tempfile
from unittest.mock import patch

from inspect_gguf import inspect

ROOT=Path(__file__).resolve().parent


def string(text):
    data=text.encode();return struct.pack('<Q',len(data))+data


def fixture():
    pairs=[('general.architecture',8,'qwen3'),('general.name',8,'synthetic-control'),
           ('qwen3.block_count',4,1),('qwen3.attention.head_count_kv',4,1),
           ('qwen3.attention.key_length',4,2),('qwen3.attention.value_length',4,2),
           ('tokenizer.chat_template',8,'PRIVATE_SENTINEL_NOT_FOR_OUTPUT')]
    header=b'GGUF'+struct.pack('<IQQ',3,2,len(pairs))
    for key,kind,value in pairs:header+=string(key)+struct.pack('<I',kind)+(string(value) if kind==8 else struct.pack('<I',value))
    for name,dimensions,offset in [('token_embd.weight',[2,3],0),('blk.0.ffn_up.weight',[2,4],32)]:
        header+=string(name)+struct.pack('<I',len(dimensions))+b''.join(struct.pack('<Q',d) for d in dimensions)+struct.pack('<IQ',0,offset)
    boundary=(len(header)+31)//32*32
    return header+b'\0'*(boundary-len(header))+b'\xAA'*64,boundary


def controls():
    data,boundary=fixture()
    class HeaderOnly(io.BytesIO):
        def read(self,count=-1):
            end=len(data) if count<0 else self.tell()+count
            if end>boundary:raise AssertionError('Tensor payload was read')
            return super().read(count)
    with tempfile.TemporaryDirectory() as temp:
        path=Path(temp)/'control.gguf';path.write_bytes(data)
        with patch.object(Path,'open',return_value=HeaderOnly(data)):r=inspect(path)
        assert r['stored_parameters']==14 and r['tensor_count']==2
        assert r['tensors'][0]['logical_shape']==[3,2]
        assert r['parameter_groups']['token_embedding']['parameters']==6
        assert r['parameter_groups']['mlp_matrices']['parameters']==8
        assert r['embedding_tied_in_file']
        assert r['theoretical_f16_kv_bytes_at_32768_tokens']==262144
        assert 'PRIVATE_SENTINEL' not in json.dumps(r)
        path.write_bytes(data[:boundary-1])
        try:inspect(path)
        except ValueError:pass
        else:raise AssertionError('Truncated directory accepted')
    observations=json.loads((ROOT/'local-model-structure.json').read_text())['models']
    assert len(observations)==6
    for model in observations:
        assert sum(g['parameters'] for g in model['parameter_groups'].values())==model['stored_parameters']
        assert sum(model['tensor_types'].values())==model['tensor_count']
        assert sum(g['storage_bytes'] for g in model['parameter_groups'].values())==model['file_bytes']-model['data_start']
    expected=[(36,2560,9728,32,4.5,4022468096),(36,4096,12288,32,4.5,8190735360),(64,5120,25600,64,8.0,32762123264)]
    audit=json.loads((ROOT/'serving-audit.json').read_text())
    configs={row['config']['hidden_size']:row['config'] for row in audit['upstream_configs'] if row['config']['model_type']=='qwen3'}
    for model,(layers,width,mlp,heads,cache,parameters) in zip(observations,expected):
        meta=model['metadata'];config=configs[width];tensors={t['name']:t for t in model['tensors']}
        assert model['stored_parameters']==parameters
        assert meta['qwen3.block_count']==config['num_hidden_layers']==layers
        assert meta['qwen3.embedding_length']==config['hidden_size']==width
        assert meta['qwen3.feed_forward_length']==config['intermediate_size']==mlp
        assert meta['qwen3.attention.head_count']==config['num_attention_heads']==heads
        assert meta['qwen3.attention.head_count_kv']==config['num_key_value_heads']==8
        assert model['theoretical_f16_kv_bytes_at_32768_tokens']==cache*2**30
        assert tensors['blk.0.attn_q.weight']['logical_shape']==[heads*128,width]
        assert tensors['blk.0.ffn_up.weight']['logical_shape']==[mlp,width]
        assert model['embedding_tied_in_file']==config['tie_word_embeddings']
    gemma,sidecar=observations[-2:]
    assert gemma['stored_parameters']+sidecar['stored_parameters']==7996157674
    table=next(t for t in gemma['tensors'] if t['name']=='per_layer_token_embd.weight')
    assert table['logical_shape']==[262144,42*256] and table['elements']==2818572288
    assert gemma['metadata']['gemma4.attention.shared_kv_layers']==18
    assert sum(gemma['metadata']['gemma4.attention.sliding_window_pattern'])==35
    # Arithmetic only: predicted parameter budgets are not trained students.
    qwen8=observations[1];fixed=qwen8['stored_parameters']-qwen8['parameter_groups']['mlp_matrices']['parameters']
    budgets=[fixed+36*3*4096*m for m in (12288,10752,9216,7680)]
    assert budgets==[8190735360,7511258112,6831780864,6152303616]
    return {'directory_only_no_tensor_payload':True,'tokenizer_template_omitted':True,'truncation_rejected':True,
            'observed_model_files':6,'qwen_configuration_and_shape_crosschecks':3,'gemma_sidecar_accounted':True,
            'parameter_budget_calculations':'arithmetic only; no compression performed'}


if __name__=='__main__':print(json.dumps(controls(),indent=2))
