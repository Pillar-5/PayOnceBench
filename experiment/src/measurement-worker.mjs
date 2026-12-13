import {DatabaseSync} from 'node:sqlite';import {executeProfile} from './service-execution.mjs';
process.send({ready:true,pid:process.pid});
process.once('message',async c=>{try{let db;
 if(['B2','B3'].includes(c.configuration)){db=new DatabaseSync(c.database);db.exec('PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL; CREATE TABLE IF NOT EXISTS intents(id TEXT PRIMARY KEY,result TEXT)');db.prepare('INSERT OR IGNORE INTO intents(id) VALUES(?)').run(c.id);}
 const output=await executeProfile(c,c.id,c.height,db,null);process.send({completed:true,pid:process.pid,cached:output.cached,result:JSON.parse(output.result)});db?.close();process.disconnect();
}catch(e){process.send({error:e.code||e.name});process.exitCode=1;process.disconnect();}});
