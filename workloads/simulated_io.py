"""Pure synthetic file/network/framing models; never opens a socket or host path."""
import hashlib
from contracts.plugins import SIMULATORS, validate_parameters
from contracts.runner_v1 import strict_json
from contracts.v1 import ContractError


def compare(plugin,inputs,parameters):
    if plugin not in SIMULATORS:raise ContractError('Unknown synthetic IO model.')
    validate_parameters(plugin,parameters)
    if set(inputs)!={'expected','actual'} or any(not isinstance(v,bytes) or not 0<len(v)<=1024*1024 for v in inputs.values()):
        raise ContractError('Bounded explicit input bytes required.')
    result={'schema_version':1,'plugin':plugin,'source':'simulated','parameters':parameters,
            'outcome':'ERROR','evaluation_status':'NOT_EVALUATED','errors':[],
            'inputs':{k:{'raw_sha256':hashlib.sha256(v).hexdigest(),'raw_size':len(v)} for k,v in inputs.items()},
            'summary':None,'details':[]}
    try:
        if plugin=='simulated_file_io':
            expected,actual=inputs['expected'],inputs['actual']
            differing=sum(a!=b for a,b in zip(expected,actual))+abs(len(expected)-len(actual))
            result['summary']={'expected_bytes':len(expected),'actual_bytes':len(actual),'differing_positions':differing}
            failed=differing>0
        else:
            if any(len(v)>16384 for v in inputs.values()):raise ContractError('Trace inputs exceed 16 KiB.')
            expected,actual=(strict_json(inputs[k]) for k in ('expected','actual'))
            if plugin=='simulated_network_trace':
                if not isinstance(expected,dict) or set(expected)!={'sequences','max_latency_ms'} or not isinstance(actual,dict) or set(actual)!={'packets'}:
                    raise ContractError('Use declared sequence and latency policy with actual packet trace.')
                sequences=expected['sequences'];packets=actual['packets'];limit=expected['max_latency_ms']
                if not isinstance(sequences,list) or not 1<=len(sequences)<=256 or any(type(v) is not int or not 0<=v<=65535 for v in sequences) or len(set(sequences))!=len(sequences):
                    raise ContractError('Invalid expected sequence list.')
                if type(limit) is not int or not 0<=limit<=60000 or not isinstance(packets,list) or len(packets)>256:
                    raise ContractError('Invalid latency/packet bounds.')
                if any(not isinstance(p,dict) or set(p)!={'sequence','latency_ms'} or type(p['sequence']) is not int or not 0<=p['sequence']<=65535 or type(p['latency_ms']) is not int or not 0<=p['latency_ms']<=60000 for p in packets):
                    raise ContractError('Invalid packet trace.')
                observed=[p['sequence'] for p in packets]
                result['summary']={'missing_packets':len(set(sequences)-set(observed)),'extra_packets':len(set(observed)-set(sequences)),
                    'duplicate_packets':len(observed)-len(set(observed)),'sequence_matches':observed==sequences,
                    'over_latency_packets':sum(p['latency_ms']>limit for p in packets),'max_latency_ms':max((p['latency_ms'] for p in packets),default=0),'latency_unit':'ms'}
                failed=observed!=sequences or result['summary']['over_latency_packets']>0
            else:
                if not isinstance(expected,dict) or set(expected)!={'messages'} or not isinstance(actual,dict) or set(actual)!={'frames'}:
                    raise ContractError('Use expected messages and framed communication trace.')
                messages,frames=expected['messages'],actual['frames']
                if not isinstance(messages,list) or not 1<=len(messages)<=128 or not isinstance(frames,list) or len(frames)>128:
                    raise ContractError('Invalid message/frame count.')
                def payload(value):
                    if not isinstance(value,str) or not 0<len(value)<=128 or len(value)%2 or any(c not in '0123456789abcdef' for c in value):raise ContractError('Use bounded lowercase payload hex.')
                    return bytes.fromhex(value)
                for message in messages:payload(message)
                decoded=[];bad=0
                for frame in frames:
                    if not isinstance(frame,dict) or set(frame)!={'payload','checksum'} or type(frame['checksum']) is not int or not 0<=frame['checksum']<=255:raise ContractError('Invalid frame.')
                    data=payload(frame['payload']);checksum=0
                    for byte in data:checksum^=byte
                    bad+=checksum!=frame['checksum'];decoded.append(frame['payload'])
                result['summary']={'expected_messages':len(messages),'actual_frames':len(frames),'checksum_errors':bad,'message_order_matches':decoded==messages}
                failed=bad>0 or decoded!=messages
        result.update(outcome='FAIL' if failed else 'PASS',evaluation_status='EVALUATED')
    except (ContractError,KeyError,TypeError,ValueError):
        result['errors']=['INVALID_SYNTHETIC_TRACE']
    return result


def human_report(report):
    import json
    return f"{report['outcome']} - {report['plugin']} (synthetic inputs; no hardware or network contact)\n"+json.dumps(report['summary'],sort_keys=True)+'\n'+('\n'.join(report['errors']))+'\n'
