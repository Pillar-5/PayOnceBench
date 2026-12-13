"""Offline Python decoding of recorded payment calldata and actual ERC20 receipts."""
TRANSFER='0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
def number(x):return int(x,16) if isinstance(x,str) and x.startswith('0x') else int(x)
def address(word):return '0x'+word[-40:].lower()
def check_payment(record,payload,task,plan):
    tx,receipt=record['tx'],record['receipt'];data=bytes.fromhex(tx['input'][2:]);args=data[4:]
    assert tx['hash']==receipt['transactionHash']==record['hash']
    assert tx['from'].lower()==plan['wallet'].lower()
    assert number(tx['chainId'])==11155111 and number(tx['value'])==0
    asset=plan['assets'][task['assetId']]['address'].lower()
    assert payload['accepted']['asset'].lower()==asset
    assert payload['accepted']['amount']==task['price']
    assert payload['accepted']['payTo'].lower()==plan['recipient'].lower()
    words=[args[i:i+32].hex() for i in range(0,len(args),32)]
    if task['assetId']=='USDC':
        assert data[:4].hex()=='e3ee160e' and tx['to'].lower()==asset
        a=payload['payload']['authorization']
        assert address(words[0])==a['from'].lower()==plan['wallet'].lower()
        assert address(words[1])==a['to'].lower()==plan['recipient'].lower()
        assert int(words[2],16)==number(a['value'])==int(task['price'])
        assert int(words[3],16)==number(a['validAfter'])
        assert int(words[4],16)==number(a['validBefore'])
        assert int(words[5],16)==number(a['nonce'])
        sig=words[7]+words[8]+f'{int(words[6],16):02x}'
    else:
        assert data[:4].hex()=='13cd3b53' and tx['to'].lower()==plan['settlementProxy'].lower()
        a=payload['payload']['permit2Authorization']
        assert address(words[0])==a['permitted']['token'].lower()==asset
        assert int(words[1],16)==number(a['permitted']['amount'])==int(task['price'])
        assert int(words[2],16)==number(a['nonce'])
        assert int(words[3],16)==number(a['deadline'])
        assert address(words[4])==a['from'].lower()==plan['wallet'].lower()
        assert address(words[5])==a['witness']['to'].lower()==plan['recipient'].lower()
        assert int(words[6],16)==number(a['witness']['validAfter'])
        offset=int(words[7],16);length=int.from_bytes(args[offset:offset+32]);sig=args[offset+32:offset+32+length].hex()
    assert sig==payload['payload']['signature'][2:].lower()
    matches=[]
    for log in receipt['logs']:
        if log['address'].lower()!=asset or log['topics'][0].lower()!=TRANSFER:continue
        if address(log['topics'][1])==plan['wallet'].lower() and address(log['topics'][2])==plan['recipient'].lower() and number(log['data'])==int(task['price']):matches.append(log)
    status=number(receipt['status']);assert status in (0,1)
    assert len(matches)==status
    return bool(status)
