// The browser captures audio only. Recognition runs on DocEcho's loopback server.
async function monoPcm(browser,recording){
  const rate=16000;
  const audio=await new browser.OfflineAudioContext(1,1,rate).decodeAudioData(await recording.arrayBuffer());
  const length=Math.min(audio.length,rate*30);
  const bytes=new DataView(new ArrayBuffer(length*2));
  const channels=Array.from({length:audio.numberOfChannels},(_,i)=>audio.getChannelData(i));
  for(let i=0;i<length;i++){
    let value=0;
    for(const channel of channels)value+=channel[i];
    bytes.setInt16(i*2,Math.round(32767*Math.max(-1,Math.min(1,value/channels.length))),true);
  }
  return new Blob([bytes],{type:"application/octet-stream"});
}

export function voiceControls(browser, input, notify, synthesize, transcribe, status=()=>{}){
  let active=null;
  function finish(job){
    if(active!==job)return;
    active=null;
    if(job.dictating)status("");
    if(job.url)URL.revokeObjectURL(job.url);
    job.button.setAttribute("aria-pressed","false");
    job.button.title=job.title;
    job.button.setAttribute("aria-label",job.title);
  }
  function stop(){
    if(!active)return;
    const job=active;
    finish(job);
    job.cancel?.();
  }
  function begin(button,label){
    const same=active?.button===button;
    stop();
    if(same)return;
    active={button,title:button.title};
    button.setAttribute("aria-pressed","true");
    button.title=label;
    button.setAttribute("aria-label",label);
    return active;
  }
  async function speak(button,text){
    const job=begin(button,"Stop reading");
    if(!job)return;
    const engine=browser.speechSynthesis;
    const voices=engine?.getVoices().filter(v=>v.localService===true)||[];
    const voice=voices.find(v=>v.lang.toLowerCase()===browser.navigator.language.toLowerCase())||
                voices.find(v=>v.lang.startsWith("en"))||voices[0];
    try{
      if(!voice||!browser.SpeechSynthesisUtterance){
        if(!synthesize){
          finish(job);
          return notify("No local voice is available.");
        }
        const controller=new AbortController();
        job.cancel=()=>controller.abort();
        const wav=await synthesize(text,controller.signal);
        if(active!==job)return;
        job.url=URL.createObjectURL(wav);
        const audio=new browser.Audio(job.url);
        job.cancel=()=>audio.pause();
        audio.onended=()=>finish(job);
        audio.onerror=()=>{
          if(active===job)notify("Local audio could not be played.");
          finish(job);
        };
        await audio.play();
        return;
      }
      const speech=new browser.SpeechSynthesisUtterance(text);
      speech.voice=voice;
      speech.lang=voice.lang;
      speech.onend=()=>finish(job);
      speech.onerror=()=>{
        if(active===job)notify("Local playback stopped. Check your installed voice.");
        finish(job);
      };
      job.cancel=()=>engine.cancel();
      engine.speak(speech);
    }catch(error){
      if(active!==job)return;
      finish(job);
      notify(error.message||"Could not play this answer locally.");
    }
  }
  async function dictate(button){
    if(active?.button===button&&active.recording){
      active.recording.stop();
      active.recording=null;
      return;
    }
    const job=begin(button,"Cancel dictation");
    if(!job)return;
    job.dictating=true;
    if(!browser.navigator.mediaDevices?.getUserMedia||!browser.MediaRecorder||!browser.OfflineAudioContext){
      finish(job);
      return notify("Microphone recording is unavailable. Open DocEcho in a recent browser on this PC.");
    }
    status("Waiting for microphone permission…");
    try{
      const stream=await browser.navigator.mediaDevices.getUserMedia({audio:{channelCount:1}});
      let timer,deadline;
      function release(){
        clearInterval(timer);
        clearTimeout(deadline);
        stream.getTracks().forEach(track=>track.stop());
      }
      if(active!==job)return release();
      job.cancel=release;
      const recorder=new browser.MediaRecorder(stream);
      const chunks=[];
      recorder.ondataavailable=e=>{if(active===job&&e.data.size)chunks.push(e.data)};
      recorder.onerror=()=>{
        if(active!==job)return;
        stop();
        notify("Recording failed. Please try again.");
      };
      recorder.onstop=async()=>{
        release();
        if(active!==job)return;
        job.recording=null;
        button.title="Cancel dictation";
        button.setAttribute("aria-label",button.title);
        status("Transcribing locally…");
        const controller=new AbortController();
        job.cancel=()=>controller.abort();
        try{
          const pcm=await monoPcm(browser,new Blob(chunks,{type:recorder.mimeType}));
          if(active!==job)return;
          const {text}=await transcribe(pcm,controller.signal);
          if(active!==job)return;
          const draft=[input.value.trimEnd(),text.trim()].filter(Boolean).join(" ");
          if(draft.length>input.maxLength)notify("Question too long. Shorten it and dictate again.");
          else{input.value=draft;input.focus()}
        }catch(error){
          if(active===job)notify(error.name==="EncodingError"?"Recording too short or unreadable. Please try again.":error.message);
        }finally{finish(job)}
      };
      recorder.start();
      job.recording=recorder;
      button.title="Finish dictation";
      button.setAttribute("aria-label",button.title);
      const start=Date.now();
      const tick=()=>status("Listening · "+Math.floor((Date.now()-start)/1000)+" / 30s · Press stop to finish");
      tick();
      timer=setInterval(tick,1000);
      deadline=setTimeout(()=>{if(recorder.state==="recording")recorder.stop()},30000);
    }catch(error){
      if(active!==job)return;
      stop();
      notify(error.name==="NotAllowedError"?"Allow microphone access to dictate.":"Could not start the microphone. Check your input device.");
    }
  }
  return {speak,dictate,stop};
}
