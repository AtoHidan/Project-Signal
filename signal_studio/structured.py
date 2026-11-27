"""Small strict validator for the JSON Schema subset used by local inference."""
import json
import math


class StructuredOutputError(ValueError):
    pass


def validate(value, schema, path='$'):
    if 'oneOf' in schema:
        matches=0
        for branch in schema['oneOf']:
            try:validate(value,branch,path);matches+=1
            except StructuredOutputError:pass
        if matches!=1:raise StructuredOutputError(f'{path}: does not match one allowed source-window schema')
    kind=schema.get('type')
    types={'object':dict,'array':list,'string':str,'integer':int,'boolean':bool}
    if kind=='number':
        if type(value) not in (int,float) or not math.isfinite(value):
            raise StructuredOutputError(f'{path}: expected finite number')
    elif kind in types and type(value) is not types[kind]:
        raise StructuredOutputError(f'{path}: expected {kind}')
    if 'enum' in schema and value not in schema['enum']:
        raise StructuredOutputError(f'{path}: unsupported value')
    if kind in ('number','integer'):
        if not math.isfinite(value) or value<schema.get('minimum',-math.inf) or value>schema.get('maximum',math.inf):
            raise StructuredOutputError(f'{path}: number outside supplied bounds')
    if kind=='object':
        if set(schema.get('required',[]))-set(value):raise StructuredOutputError(f'{path}: missing fields')
        props=schema.get('properties',{})
        if schema.get('additionalProperties') is False and set(value)-set(props):raise StructuredOutputError(f'{path}: unknown fields')
        for k,v in value.items():
            if k in props:validate(v,props[k],path+'.'+k)
    if kind=='array':
        if not schema.get('minItems',0)<=len(value)<=schema.get('maxItems',10000):raise StructuredOutputError(f'{path}: invalid item count')
        if schema.get('uniqueItems') and len({json.dumps(x,sort_keys=True) for x in value})!=len(value):raise StructuredOutputError(f'{path}: duplicate items')
        for i,v in enumerate(value):validate(v,schema.get('items',{}),f'{path}[{i}]')
    if kind=='string' and len(value)>schema.get('maxLength',12000):raise StructuredOutputError(f'{path}: text exceeds bound')
    return value
