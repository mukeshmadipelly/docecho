import test from "node:test";
import assert from "node:assert/strict";
import {voiceControls} from "../docecho/web/voice.js";

function setup(){
  const messages=[], browser={navigator:{language:"en-US"}};
  const field={value:"Please",maxLength:5000,focus(){}};
  const button={title:"Voice",setAttribute(k,v){this[k]=v}};
  return {field,button,browser,messages,voice:voiceControls(browser,field,m=>messages.push(m))};
}

test("playback skips remote voices and cancels on a second click",()=>{
  const {browser,button,voice,messages}=setup();
  const voices=[{lang:"en-US",localService:false}];
  let playing;
  browser.SpeechSynthesisUtterance=class { constructor(text){this.text=text} };
  browser.speechSynthesis={getVoices:()=>voices,speak:u=>playing=u,cancel:()=>playing=null};
  voice.speak(button,"Private answer");
  assert.equal(playing,undefined);
  assert.match(messages[0],/No local voice/);
  voices.push({lang:"en-GB",localService:true});
  voice.speak(button,"Private answer");
  assert.equal(playing.voice,voices[1]);
  assert.equal(playing.text,"Private answer");
  voice.speak(button,"Private answer");
  assert.equal(playing,null);
  assert.equal(button["aria-pressed"],"false");
});

test("Windows fallback plays a local blob and drops cancelled responses",async()=>{
  const {browser,button,field}=setup();
  let playing=false;
  browser.Audio=class {
    constructor(url){assert.match(url,/^blob:/)}
    play(){playing=true}
    pause(){playing=false}
  };
  const voice=voiceControls(browser,field,assert.fail,async text=>new Blob([text]));
  await voice.speak(button,"private");
  assert.ok(playing);
  voice.stop();
  assert.ok(!playing);
  const pending=voice.speak(button,"late");
  voice.stop();
  await pending;
  assert.ok(!playing);
});

function mockMic(browser){
  const mic={released:false};
  browser.navigator.mediaDevices={getUserMedia:async()=>({
    getTracks:()=>[{stop(){mic.released=true}}]
  })};
  browser.MediaRecorder=class {
    start(){this.state="recording";mic.recorder=this}
    stop(){
      this.state="inactive";
      this.ondataavailable({data:new Blob(["synthetic"])});
      mic.done=this.onstop();
    }
  };
  browser.OfflineAudioContext=class {
    constructor(count,size,rate){assert.equal(rate,16000)}
    async decodeAudioData(){
      return {length:3,numberOfChannels:1,getChannelData:()=>[0,1,-1]};
    }
  };
  return mic;
}

test("recording produces local PCM and appends only an editable draft",async()=>{
  const {browser,field,button}=setup();
  const mic=mockMic(browser);
  const labels=[];
  let sent;
  const voice=voiceControls(browser,field,assert.fail,null,async pcm=>{
    sent=pcm;
    return {text:"summarize my file"};
  },s=>labels.push(s));
  await voice.dictate(button);
  assert.equal(button.title,"Finish dictation");
  await voice.dictate(button);
  await mic.done;
  assert.ok(mic.released);
  assert.equal(sent.type,"application/octet-stream");
  assert.deepEqual([...new Int16Array(await sent.arrayBuffer())],[0,32767,-32767]);
  assert.equal(field.value,"Please summarize my file");
  assert.ok(labels.includes("Transcribing locally…"));
  assert.equal(labels.at(-1),"");
});

test("cancelling before permission or during transcription ignores late results",async()=>{
  const {browser,field,button}=setup();
  const mic=mockMic(browser);
  let done,signal;
  const voice=voiceControls(browser,field,assert.fail,null,(_,s)=>{
    signal=s;
    return new Promise(resolve=>done=resolve);
  });
  const pending=voice.dictate(button);
  voice.stop();
  await pending;
  assert.ok(mic.released);
  assert.equal(mic.recorder,undefined);
  await voice.dictate(button);
  await voice.dictate(button);
  await new Promise(resolve=>setImmediate(resolve));
  voice.stop();
  assert.ok(signal.aborted);
  done({text:"late result"});
  await mic.done;
  assert.equal(field.value,"Please");
});

test("cancelled recording never reaches the server and denied permission is explained",async()=>{
  const {browser,field,button,messages}=setup();
  const mic=mockMic(browser);
  const voice=voiceControls(browser,field,m=>messages.push(m),null,assert.fail);
  await voice.dictate(button);
  voice.stop();
  await mic.recorder.onstop();
  assert.ok(mic.released);
  assert.equal(field.value,"Please");
  browser.navigator.mediaDevices.getUserMedia=async()=>{throw {name:"NotAllowedError"}};
  await voice.dictate(button);
  assert.match(messages.pop(),/Allow microphone/);
  assert.equal(button["aria-pressed"],"false");
});
