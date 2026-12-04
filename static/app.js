const sendButton=document.getElementById('send');
if(sendButton){
 const input=document.getElementById('message'), chat=document.getElementById('chat'), mode=document.getElementById('mode');
 function addBubble(text,who){const div=document.createElement('div');div.className='bubble '+who;div.textContent=text;chat.appendChild(div);chat.scrollTop=chat.scrollHeight;return div;}
 async function send(){const message=input.value.trim();if(!message)return;addBubble(message,'user');input.value='';sendButton.disabled=true;sendButton.textContent='Thinking…';const pending=addBubble('Preparing a safe answer…','bot');try{const response=await fetch('/api/assistant',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message,mode:mode.value})});const data=await response.json();pending.textContent=data.answer||data.error||'No answer returned.';}catch(e){pending.textContent='Unable to reach the assistant. Please try again.';}finally{sendButton.disabled=false;sendButton.textContent='Send ↑';chat.scrollTop=chat.scrollHeight;}}
 sendButton.addEventListener('click',send);input.addEventListener('keydown',e=>{if(e.key==='Enter')send();});
}
