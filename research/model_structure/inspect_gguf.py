"""Read GGUF v2/v3 metadata and tensor directories without loading tensor data.

Outputs architecture metadata, shapes and parameter counts; omits tokenizer data,
chat templates, local parent paths and arbitrary provenance strings. No GPU,
model deserialization framework, network request or inference is used.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import re
import struct

FORMATS={0:'B',1:'b',2:'H',3:'h',4:'I',5:'i',6:'f',7:'?',10:'Q',11:'q',12:'d'}
TYPES={0:'F32',1:'F16',2:'Q4_0',3:'Q4_1',6:'Q5_0',7:'Q5_1',8:'Q8_0',9:'Q8_1',
       10:'Q2_K',11:'Q3_K',12:'Q4_K',13:'Q5_K',14:'Q6_K',15:'Q8_K',30:'BF16'}
PREFIXES={'qwen3','llama','gemma4','clip'}


class Reader:
    def __init__(self,stream,size):self.stream,self.size=stream,size
    def number(self,fmt):
        size=struct.calcsize('<'+fmt);data=self.stream.read(size)
        if len(data)!=size:raise ValueError('Truncated GGUF directory')
        return struct.unpack('<'+fmt,data)[0]
    def skip(self,count):
        if count<0 or self.stream.tell()+count>self.size:raise ValueError('GGUF value extends beyond file')
        self.stream.seek(count,1)
    def string(self,keep=True):
        size=self.number('Q')
        if not keep:self.skip(size);return None
        if size>1_048_576:raise ValueError('Unexpectedly long GGUF directory string')
        data=self.stream.read(size)
        if len(data)!=size:raise ValueError('Truncated GGUF string')
        return data.decode('utf-8')
    def value(self,kind,keep=True):
        if kind in FORMATS:
            if keep:return self.number(FORMATS[kind])
            self.skip(struct.calcsize('<'+FORMATS[kind]));return None
        if kind==8:return self.string(keep)
        if kind==9:
            subtype=self.number('I');count=self.number('Q')
            if count>10_000_000:raise ValueError('Unreasonable GGUF metadata array')
            if not keep and subtype in FORMATS:self.skip(count*struct.calcsize('<'+FORMATS[subtype]));return None
            if keep and count>1024:raise ValueError('Unexpectedly large architecture metadata array')
            values=[self.value(subtype,keep) for _ in range(count)]
            return values if keep else None
        raise ValueError(f'Unsupported GGUF metadata type {kind}')


def category(name,dimensions):
    if 'per_layer' in name or re.fullmatch(r'blk\.\d+\.(inp_gate|proj|post_norm)\.weight',name):return 'per_layer_embeddings_and_projections'
    if name=='token_embd.weight':return 'token_embedding'
    if name=='output.weight':return 'output_projection'
    if len(dimensions)==2 and re.search(r'\.ffn_(gate|up|down)\.weight$',name):return 'mlp_matrices'
    if len(dimensions)==2 and re.search(r'\.attn_(q|k|v|qkv|output)\.weight$',name):return 'attention_matrices'
    return 'other'


def inspect(path):
    size=path.stat().st_size
    with path.open('rb') as stream:
        if stream.read(4)!=b'GGUF':raise ValueError('Expected little-endian GGUF')
        r=Reader(stream,size);version=r.number('I')
        if version not in (2,3):raise ValueError('Only GGUF v2/v3 are supported')
        count,kv_count=r.number('Q'),r.number('Q')
        if count>100_000 or kv_count>100_000:raise ValueError('Unreasonable GGUF directory size')
        metadata={}
        for _ in range(kv_count):
            key=r.string();kind=r.number('I')
            keep=key in ('general.architecture','general.name','general.file_type','general.quantization_version','general.alignment') or key.split('.')[0] in PREFIXES
            value=r.value(kind,keep)
            if keep:metadata[key]=value
        tensors=[]
        for _ in range(count):
            name=r.string();n=r.number('I')
            if n>8:raise ValueError('Unreasonable tensor rank')
            dimensions=[r.number('Q') for _ in range(n)];kind=r.number('I');offset=r.number('Q')
            tensors.append({'name':name,'gguf_dimensions':dimensions,'logical_shape':dimensions[::-1],
                            'elements':math.prod(dimensions),'ggml_type_id':kind,
                            'ggml_type':TYPES.get(kind,f'type_{kind}'),'offset':offset,
                            'category':category(name,dimensions)})
        directory_end=stream.tell();alignment=metadata.get('general.alignment',32)
        if alignment<1 or alignment>1_048_576:raise ValueError('Invalid GGUF alignment')
        data_start=((directory_end+alignment-1)//alignment)*alignment
        if data_start>size:raise ValueError('Tensor payload missing')
        stream.seek(0);header_hash=hashlib.sha256(stream.read(directory_end)).hexdigest()
    groups=defaultdict(Counter);types=Counter()
    ordered=sorted(tensors,key=lambda t:t['offset'])
    for i,t in enumerate(ordered):
        end=ordered[i+1]['offset'] if i+1<len(ordered) else size-data_start
        if t['offset']<0 or end<t['offset'] or end>size-data_start:raise ValueError('Invalid tensor offset')
        t['storage_bytes_including_following_padding']=end-t['offset'];g=groups[t['category']]
        g['tensors']+=1;g['parameters']+=t['elements'];g['storage_bytes']+=end-t['offset'];types[t['ggml_type']]+=1
    total=sum(t['elements'] for t in tensors)
    result={'file':path.name,'file_bytes':size,'gguf_version':version,'directory_bytes':directory_end,
            'directory_sha256':header_hash,'data_start':data_start,'tensor_count':count,
            'stored_parameters':total,'effective_file_bits_per_stored_parameter':size*8/total,
            'metadata':metadata,'parameter_groups':dict(groups),'tensor_types':dict(types),'tensors':tensors}
    arch=metadata.get('general.architecture')
    if any(t['name']=='token_embd.weight' for t in tensors):
        result['embedding_tied_in_file']=not any(t['name']=='output.weight' for t in tensors)
    if arch=='qwen3':
        layers=metadata[arch+'.block_count'];heads=metadata[arch+'.attention.head_count_kv']
        key_dim=metadata[arch+'.attention.key_length'];value_dim=metadata[arch+'.attention.value_length']
        result['theoretical_f16_kv_bytes_at_32768_tokens']=layers*32768*heads*(key_dim+value_dim)*2
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('models',type=Path,nargs='+');p.add_argument('--output',type=Path);p.add_argument('--full-index',action='store_true')
    a=p.parse_args();data={'schema':1,'method':'Read-only GGUF directory inspection; tensor payloads were not loaded. File hashes, if supplied separately, are not reverified by this tool.',
                          'models':[inspect(path) for path in a.models]}
    if not a.full_index:
        for model in data['models']:
            all_tensors=model['tensors']
            model['full_tensor_directory_sha256']=hashlib.sha256(json.dumps(all_tensors,sort_keys=True).encode()).hexdigest()
            model['tensor_index_scope']='Representative tensors; use --full-index for every tensor.'
            special={'token_embd.weight','output.weight','per_layer_token_embd.weight','per_layer_model_proj.weight','per_layer_proj_norm.weight'}
            model['tensors']=[t for t in all_tensors if t['name'] in special or t['name'].startswith('blk.0.') or model['metadata'].get('general.architecture')=='gemma4' and t['name'].startswith('blk.5.')]
            if not model['tensors']:model['tensors']=all_tensors[:12]
    text=json.dumps(data,indent=2)+'\n'
    if a.output:a.output.write_text(text)
    else:print(text,end='')
