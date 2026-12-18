// Exercise the real player with a deterministic Web Audio clock.
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const assert = require('node:assert/strict');
function element() {
  return {textContent:'', events:{}, attributes:{}, classList:{toggle(){}},
    setAttribute(k,v){this.attributes[k]=v;}, addEventListener(k,v){this.events[k]=v;},
    after(next){this.next=next;}};
}
const elements = Object.fromEntries(['music-toggle','profile-song','music-status','song-title'].map(id=>[id,element()]));
const contexts=[];
class AudioContext {
  constructor(){this.state='running';this.currentTime=0;this.destination={};this.oscillators=[];contexts.push(this);}
  createGain(){return {gain:{value:0,setValueAtTime(){},linearRampToValueAtTime(){},exponentialRampToValueAtTime(){}},connect(){},disconnect(){}};}
  createOscillator(){const oscillator={frequency:{value:0},connect(){},disconnect(){},start(){},stop(at){assert(Number.isFinite(at));this.end=at;}};this.oscillators.push(oscillator);return oscillator;}
  resume(){return Promise.resolve();}
  close(){this.state='closed';return Promise.resolve();}
}
const preferences = {'haus-music':'on'};
const navigator = {maxTouchPoints:5,audioSession:{type:'auto'}};
runInNewContext(readFileSync('static/app.js','utf8').split('// Public-domain carol melodies; sources documented in README.')[1], {
  navigator,
  document:{getElementById:id=>elements[id],createElement:element},
  window:{AudioContext,addEventListener(){}},seasonControls:{prepend(){}},
  readPreference:key=>preferences[key],savePreference:(key,value)=>preferences[key]=value,
});
const play=elements['music-toggle'];
const title=()=>elements['song-title'].textContent;
const status=()=>elements['music-status'].textContent;
const finish=()=>contexts.at(-1).oscillators.at(-1).onended();
assert.equal(contexts.length,0,'touch devices wait for explicit play even with a saved on preference');
play.events.click();
assert.equal(title(),'Coventry Carol');
assert.equal(navigator.audioSession.type,'playback');
finish();assert.equal(title(),'Joy to the World');
finish();assert.equal(title(),'The Twelve Days of Christmas');
for(let day=1;day<=12;day++){
  assert(status().includes(`Day ${day} of 12`));
  finish();
}
assert.equal(title(),'Coventry Carol','last verse loops back to first song');
play.next.events.click();assert.equal(title(),'Joy to the World');
const stale=contexts.at(-1).oscillators.at(-1);
play.events.click();assert.equal(preferences['haus-music'],'off');
assert.equal(navigator.audioSession.type,'auto');
stale.onended();assert.equal(title(),'Joy to the World','stopped audio cannot advance');
assert(status().includes('press play'));
const count=contexts.length;
play.next.events.click();assert.equal(title(),'The Twelve Days of Christmas');
assert.equal(contexts.length,count,'skipping while stopped stays silent');
play.events.click();assert(status().includes('Day 1 of 12'));
delete navigator.audioSession;
play.events.click(); play.events.click();
assert(status().includes('playing'),'browsers without AudioSession still play');
console.log('Passed: autoplay preference, all song/verse transitions, repeat, skip, stop, and stale callback protection.');
