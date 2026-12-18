import {expect,it} from 'vitest';
import {kbConclusion} from './kbConclusion';
it('keeps missing observations out of the denominator and avoids a false pass',()=>{
 expect(kbConclusion([{status:'未采集'}])).toContain('无法判断');
 expect(kbConclusion([{status:'命中',rank:2},{status:'未命中'},{status:'接口失败'}])).toContain('1/2');
 expect(kbConclusion([{status:'命中',rank:2}])).toContain('第 2');
});

it('excludes invalid hits and retains normal empty misses', () => {
  expect(kbConclusion([{status:'命中',rank:5},{status:'未命中'},{status:'命中',rank:1}],3)).toContain('1/2');
  expect(kbConclusion([{status:'命中',rank:5}],5)).toContain('1/1');
});
