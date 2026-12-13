import {once} from 'node:events';
export async function terminateChild(child){
 if(!child?.pid||child.exitCode!==null||child.signalCode!==null)return;
 const exited=once(child,'exit');if(!child.killed)child.kill('SIGKILL');await exited;
}
