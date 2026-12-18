import {expect,it} from 'vitest';
import {reportIO} from './reportIO';
it('distinguishes observed empty from missing and never exposes gold',()=>{
 const q={question:'query',gold:[{quote:'private'}],items:[],status:'未命中'};
 expect(reportIO(q)).toEqual({input:'query',output:[]});
 expect(reportIO({...q,status:'接口失败'}).output).toBeUndefined();
});
