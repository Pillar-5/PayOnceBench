// Read-only validation against a genuine public block; not a payment trial.
import fs from 'node:fs';import {provider,RPCS} from './common.mjs';import {verifyReceiptCommitment} from './receipt-proof.mjs';
const p=provider(RPCS[1]);try{const b=JSON.parse(fs.readFileSync('evidence/profile-validation.json')).profile;const result=await verifyReceiptCommitment(p,b.blockHash,'evidence/readiness-receipt-proofs');console.log(JSON.stringify({blockHash:b.blockHash,receiptCount:result.receiptCount,canonicalReceiptRootVerified:result.verified}));}finally{await p.destroy();}
