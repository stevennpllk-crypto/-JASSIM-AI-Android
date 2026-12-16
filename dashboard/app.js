(() => {
  const $ = (id) => document.getElementById(id);
  const state = { endpoint: localStorage.getItem("jassim_endpoint") || "", token: sessionStorage.getItem("jassim_token") || "", conversation: "web-" + Math.random().toString(36).slice(2,10), connected: false, health: null, activeController: null };
  $("conversationId").textContent = state.conversation;
  function toast(message){const el=$("toast");el.textContent=message;el.classList.add("show");setTimeout(()=>el.classList.remove("show"),2600)}
  function setStatus(ok,label){state.connected=ok;$("connectionLabel").textContent=label;$("sideStatus").textContent=label;$("chatConnection").textContent=label;document.querySelectorAll(".live-dot").forEach(x=>x.classList.toggle("online",ok));$("apiStat").textContent=ok?"متصل":"غير متصل";$("apiDetail").textContent=ok?"تم فحص /health بنجاح":"تحقق من عنوان الخادم";$("step1").textContent=ok?"✓":"●"}
  function openSettings(){$("endpoint").value=state.endpoint;$("accountEmail").value="";$("accountPassword").value="";$("accountStatus").textContent=state.token?"هناك جلسة حساب محفوظة في علامة التبويب هذه.":"سجّل الدخول أو أنشئ حساباً. لا تحتاج إلى رمز الخادم.";$("logoutAccount").disabled=!state.token;$("settingsDialog").showModal()}
  async function request(path,options={}){if(!state.endpoint)throw new Error("أدخل عنوان الخادم أولاً");const url=state.endpoint.replace(/\/$/,"")+path;const response=await fetch(url,{...options,headers:{"Content-Type":"application/json",...(state.token?{"Authorization":"Bearer "+state.token}:{}),...(options.headers||{})}});const data=await response.json().catch(()=>({}));if(!response.ok){const detail=data.message||data.error||data.detail;throw new Error("HTTP "+response.status+(detail?": "+detail:""))}return data}
  async function checkHealth(){if(!state.endpoint){setStatus(false,"لم يتم إعداد الخادم");$("engineStat").textContent="غير معروف";$("storageStat").textContent="—";return}try{const h=await request("/health");state.health=h;setStatus(!!h.ok,h.ok?"الخادم متصل":"الخادم غير جاهز");const imageReady=!!h.image_generation_ready;const imageButton=$("generateImage");if(imageButton)imageButton.disabled=!imageReady;if($("imageStatus"))$("imageStatus").textContent=imageReady?"توليد الصور جاهز · "+(h.image_model||"FLUX"):"توليد الصور غير متاح حالياً ضمن وضع الخادم الخاص الوحيد. لن نستخدم مزوّداً خارجياً للصور.";$("engineStat").textContent=h.model||h.engine||"غير معروف";$("engineDetail").textContent=h.model_ready?"النموذج جاهز للطلبات":(h.ollama_reachable?"Ollama متصل لكن النموذج غير محمّل":"محرك Ollama غير متاح");$("storageStat").textContent=h.storage||"غير معروف";$("checkedStat").textContent=new Date().toLocaleTimeString("ar-TN");$("systemEngine").textContent=h.engine||"غير معروف";$("systemStorage").textContent=h.storage||"غير معروف";$("serverUrlText").textContent=state.endpoint}catch(e){setStatus(false,"تعذر الاتصال");$("apiDetail").textContent=e.message;toast("فشل فحص الخادم: "+e.message)}}
  function addBubble(text,who){const box=document.createElement("div");box.className="bubble "+who;box.textContent=text; $("messages").appendChild(box); $("messages").scrollTop=$("messages").scrollHeight;return box}
  async function loadAccountMemory(){
    const data=await request("/api/memory/account");
    $("accountMemoryView").value=data.memory||"";
    $("memoryStatus").textContent=data.memory?"تم تحميل الذاكرة الدائمة لهذا الحساب.":"لا توجد معلومات محفوظة حالياً.";
  }
  async function loadKnowledgeStats(){
    const data=await request("/api/knowledge/stats");
    const personal=data.personal||{},shared=data.shared||{};
    $("personalKnowledgeCount").textContent=Number(personal.documents||0).toLocaleString("ar-TN");
    $("personalKnowledgeChars").textContent=Number(personal.characters||0).toLocaleString("ar-TN")+" حرف";
    $("sharedKnowledgeCount").textContent=Number(shared.documents||0).toLocaleString("ar-TN");
    $("sharedKnowledgeChars").textContent=Number(shared.characters||0).toLocaleString("ar-TN")+" حرف";
  }
  async function searchKnowledge(){
    const query=$("knowledgeQuery").value.trim();
    if(!query){$("knowledgeResults").textContent="اكتب مصطلحاً للبحث.";return}
    const area=$("knowledgeResults");area.textContent="جارٍ البحث…";
    try{
      const data=await request("/api/knowledge/search?q="+encodeURIComponent(query));
      area.replaceChildren();
      if(!data.results||!data.results.length){area.textContent="لم يُعثر على مستندات مطابقة.";return}
      for(const item of data.results){
        const card=document.createElement("article");card.className="knowledge-result";
        const heading=document.createElement("strong");heading.textContent=item.title||"مصدر معرفي";
        const scope=document.createElement("small");scope.textContent=item.scope==="personal"?"ملاحظة شخصية خاصة بحسابك":"من القاموس المشترك";
        const excerpt=document.createElement("p");excerpt.textContent=String(item.content||"").slice(0,520);
        card.append(heading,scope,excerpt);
        if(item.source_url&&/^https?:\/\//i.test(item.source_url)){
          const link=document.createElement("a");link.href=item.source_url;link.target="_blank";link.rel="noopener noreferrer";link.textContent="فتح المصدر";
          card.appendChild(link);
        }
        if(item.license_name){const license=document.createElement("small");license.className="knowledge-license";license.textContent="الترخيص: "+item.license_name;card.appendChild(license)}
        area.appendChild(card);
      }
    }catch(error){area.textContent="تعذر البحث: "+error.message}
  }
  async function refreshMemoryDashboard(){
    $("memoryStatus").textContent="جارٍ تحميل بيانات الذاكرة والمعرفة…";
    try{await Promise.all([loadAccountMemory(),loadKnowledgeStats()])}
    catch(error){$("memoryStatus").textContent="تعذر التحميل: "+error.message}
  }
  function astraElement(tag,className,text){
    const el=document.createElement(tag);
    if(className)el.className=className;
    if(text!==undefined)el.textContent=String(text);
    return el;
  }
  async function refreshAstraDashboard(){
    const statusEl=$("astraMessage"),agentsEl=$("astraAgents"),tasksEl=$("astraTasks");
    statusEl.textContent="جارٍ تحميل حالة Astra…";
    try{
      const [statusData,agentsData,tasksData,healthData]=await Promise.all([
        request("/api/astra/status"),request("/api/astra/agents"),request("/api/astra/tasks?limit=50"),request("/health")
      ]);
      const counts=statusData.task_counts||{};
      $("astraStorage").textContent=statusData.storage||"غير معروف";
      $("astraQueued").textContent=counts.queued??0;
      $("astraRunning").textContent=counts.running??0;
      $("astraAgentsCount").textContent=statusData.registered_agents_seen_90s??0;
      $("astraOllama").textContent=healthData.ollama_reachable?"متصل":"غير متصل";
      $("astraModel").textContent=healthData.model_ready?(healthData.model||"متاح"):"غير جاهز";
      $("astraModelDetail").textContent=healthData.model_loaded?"محمل في الذاكرة":(healthData.model_ready?"متاح ولم يُحمّل بعد":"غير موجود على الخادم");
      agentsEl.replaceChildren();
      (agentsData.roles||[]).forEach(role=>{
        const worker=(agentsData.registered_workers||[]).find(x=>x.role===role.id);
        const isOnline=!!worker&&Number.isFinite(Number(worker.last_seen))&&(Date.now()/1000-Number(worker.last_seen)<=90);
        const row=astraElement("div","astra-agent");
        const name=astraElement("strong","",role.id+" · "+role.description);
        const state=astraElement("span",isOnline?"worker-state online":"worker-state",isOnline?(worker.status==="busy"?"مشغول": "متصل"):"غير متصل");
        row.append(name,state);agentsEl.appendChild(row);
      });
      tasksEl.replaceChildren();
      const tasks=tasksData.tasks||[];
      if(!tasks.length)tasksEl.textContent="لا توجد مهام محفوظة حتى الآن.";
      tasks.forEach(task=>{
        const card=astraElement("div","astra-task");
        const top=astraElement("div","astra-task-top");
        const title=astraElement("strong","",task.title);
        const status=astraElement("span","astra-task-status status-"+task.status,task.status);
        top.append(title,status);card.appendChild(top);
        if(task.description)card.appendChild(astraElement("p","",task.description));
        const meta=[task.role,task.assigned_agent||"لم تُسند بعد","الأولوية "+task.priority,"محاولات "+task.attempts+"/"+task.max_attempts];
        card.appendChild(astraElement("small","astra-task-meta",meta.join(" · ")));
        if(task.result&&task.result.output)card.appendChild(astraElement("pre","astra-task-result",task.result.output));
        if(task.error_message)card.appendChild(astraElement("small","astra-task-error",task.error_message));
        if(["queued","running"].includes(task.status)){
          const cancel=astraElement("button","secondary astra-cancel","إلغاء المهمة");
          cancel.type="button";
          cancel.addEventListener("click",async()=>{
            cancel.disabled=true;
            try{await request("/api/astra/tasks/"+encodeURIComponent(task.id),{method:"DELETE"});await refreshAstraDashboard();toast("تم إلغاء المهمة")}
            catch(error){cancel.disabled=false;toast("تعذر إلغاء المهمة: "+error.message)}
          });
          card.appendChild(cancel);
        }
        tasksEl.appendChild(card);
      });
      statusEl.textContent="تم تحديث البيانات من الخادم · "+new Date().toLocaleTimeString("ar-TN");
    }catch(error){
      statusEl.textContent="تعذر تحميل Astra: "+error.message;
      agentsEl.textContent="يتطلب تسجيل الدخول وحساباً مصادقاً.";
      tasksEl.textContent="تعذر قراءة طابور المهام.";
    }
  }
  $("refreshAstra").addEventListener("click",refreshAstraDashboard);
  $("createAstraTask").addEventListener("click",async()=>{
    const title=$("astraTitle").value.trim(),description=$("astraDescription").value.trim();
    if(!title){toast("أدخل عنوان المهمة");return}
    const button=$("createAstraTask");button.disabled=true;
    $("astraMessage").textContent="جارٍ حفظ المهمة…";
    try{
      await request("/api/astra/tasks",{method:"POST",body:JSON.stringify({
        title,description,role:$("astraRole").value,priority:Number($("astraPriority").value),payload:{source:"dashboard"}
      })});
      $("astraTitle").value="";$("astraDescription").value="";
      $("astraMessage").textContent="تمت إضافة المهمة إلى الطابور.";
      await refreshAstraDashboard();toast("تم إنشاء المهمة");
    }catch(error){$("astraMessage").textContent="تعذر إنشاء المهمة: "+error.message;toast("فشل إنشاء المهمة")}
    finally{button.disabled=false}
  });
  function showView(id){document.querySelectorAll(".view").forEach(x=>x.classList.toggle("active",x.id===id));document.querySelectorAll(".nav").forEach(x=>x.classList.toggle("active",x.dataset.view===id));const names={overview:"نظرة عامة",chat:"مركز المحادثة",memory:"الذاكرة وقاعدة المعرفة",images:"استوديو الصور",systems:"الخادم والمحركات",astra:"مركز Astra"};$("pageTitle").textContent=names[id]||"JASSIM AI";if(id==="memory")refreshMemoryDashboard();if(id==="astra")refreshAstraDashboard()}
  document.querySelectorAll(".nav").forEach(b=>b.addEventListener("click",()=>showView(b.dataset.view)));
  document.querySelectorAll("[data-open]").forEach(b=>b.addEventListener("click",()=>showView(b.dataset.open)));
  $("settingsBtn").addEventListener("click",openSettings);$("heroConnect").addEventListener("click",openSettings);$("systemSettings").addEventListener("click",openSettings);$("refreshBtn").addEventListener("click",checkHealth);
  $("settingsForm").addEventListener("submit",async e=>{if(e.submitter&&e.submitter.id==="saveEndpoint"){e.preventDefault();const value=$("endpoint").value.trim().replace(/\/$/,"");if(!/^https:\/\//i.test(value)){toast("استخدم رابط HTTPS الآمن");return}state.endpoint=value;localStorage.setItem("jassim_endpoint",value);$("settingsDialog").close();await checkHealth()}});
  async function authenticateAccount(mode){
    const email=$("accountEmail").value.trim(),password=$("accountPassword").value;
    if(!email||password.length<10){toast("أدخل بريداً صحيحاً وكلمة مرور من 10 أحرف على الأقل");return}
    const button=$(mode==="register"?"registerAccount":"loginAccount");button.disabled=true;
    try{
      const response=await fetch(state.endpoint.replace(/\/$/,"")+"/api/auth/"+mode,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({email,password})});
      const data=await response.json();
      if(!response.ok)throw new Error(data.error||("HTTP "+response.status));
      if(!data.token||!data.token.startsWith("jss_"))throw new Error("لم يُرجع الخادم رمز جلسة صالحاً");
      state.token=data.token;sessionStorage.setItem("jassim_token",state.token);
      $("settingsDialog").close();toast(mode==="register"?"تم إنشاء الحساب بنجاح":"تم تسجيل الدخول");await checkHealth();
    }catch(error){toast("تعذر إتمام العملية: "+error.message)}
    finally{button.disabled=false}
  }
  $("loginAccount").addEventListener("click",()=>authenticateAccount("login"));
  $("registerAccount").addEventListener("click",()=>authenticateAccount("register"));
  $("logoutAccount").addEventListener("click",async()=>{
    if(!state.token)return;
    try{await request("/api/auth/logout",{method:"POST",body:"{}"})}catch(_){}
    state.token="";sessionStorage.removeItem("jassim_token");toast("تم تسجيل الخروج");openSettings();
  });
  $("chatForm").addEventListener("submit",async e=>{
    e.preventDefault();
    if(state.activeController){state.activeController.abort();return}
    const message=$("chatInput").value.trim();if(!message)return;
    $("chatInput").value="";addBubble(message,"user");
    if(!state.endpoint){addBubble("اربط خادم JASSIM من زر الإعدادات أولاً.","ai");return}
    const btn=e.submitter||$("chatForm").querySelector('button[type="submit"]');
    const controller=new AbortController();state.activeController=controller;
    btn.disabled=false;btn.textContent="إيقاف ■";btn.classList.add("stop-active");
    const answerBubble=addBubble("","ai");let received=false,done=false;
    try{
      if(!state.token){
        answerBubble.textContent="يلزم تسجيل الدخول قبل إرسال الرسائل. سجّل الدخول أو أنشئ حساباً للمتابعة.";
        openSettings();
        return;
      }
      const response=await fetch(state.endpoint.replace(/[/]+$/,"")+"/api/chat/stream",{
        method:"POST",signal:controller.signal,
        headers:{"Content-Type":"application/json","Accept":"text/event-stream","Authorization":"Bearer "+state.token},
        body:JSON.stringify({message,conversation_id:state.conversation})
      });
      if(response.status===401){
        state.token="";
        sessionStorage.removeItem("jassim_token");
        answerBubble.textContent="انتهت جلسة الدخول أو لم تعد صالحة. سجّل الدخول مجدداً للمتابعة.";
        openSettings();
        return;
      }
      if(!response.ok){
        const problem=await response.json().catch(()=>({}));
        const detail=problem.message||problem.error||problem.detail;
        throw new Error("HTTP "+response.status+(detail?": "+detail:""));
      }
      if(!response.body)throw new Error("المتصفح لا يدعم البث المباشر");
      const reader=response.body.getReader(),decoder=new TextDecoder("utf-8");let buffer="";
      while(true){
        const part=await reader.read();if(part.done)break;
        buffer+=decoder.decode(part.value,{stream:true});let boundary;
        while((boundary=buffer.indexOf("\n\n"))>=0){
          const block=buffer.slice(0,boundary);buffer=buffer.slice(boundary+2);
          const data=block.split(/\r?\n/).filter(line=>line.startsWith("data:")).map(line=>line.slice(5).trim()).join("\n");
          if(!data)continue;let event;try{event=JSON.parse(data)}catch(_){continue}
          if(event.type==="token"){answerBubble.textContent+=event.token||"";received=true;$("messages").scrollTop=$("messages").scrollHeight}
          else if(event.type==="done"){done=true;if(event.engine){$("engineStat").textContent=event.engine;$("engineDetail").textContent="المحرك المستخدم في آخر رد"}}
          else if(event.type==="error")throw new Error(event.error||"generation_failed");
        }
      }
      if(!received)answerBubble.textContent=done?"اكتمل الطلب دون نص.":"انتهى الاتصال دون وصول رد.";
    }catch(err){
      if(err.name==="AbortError")answerBubble.textContent=received?answerBubble.textContent+"\n\n[تم إيقاف التوليد]":"تم إيقاف التوليد.";
      else answerBubble.textContent=(received?answerBubble.textContent+"\n\n":"")+"تعذر إكمال الرد: "+err.message;
    }finally{state.activeController=null;btn.textContent="إرسال ↑";btn.classList.remove("stop-active");btn.disabled=false}
  });
  $("clearChat").addEventListener("click",()=>{state.conversation="web-"+Math.random().toString(36).slice(2,10);$("conversationId").textContent=state.conversation;$("messages").innerHTML="";const w=document.createElement("div");w.className="welcome";w.innerHTML="<div class='welcome-icon'>✳</div><b>بدأت محادثة جديدة</b><p>اكتب رسالتك للمتابعة.</p>";$("messages").appendChild(w)});
  $("generateImage").addEventListener("click",async()=>{
    const prompt=$("imagePrompt").value.trim();if(!prompt){toast("اكتب وصف الصورة أولاً");return}
    if(!state.endpoint||!state.token){toast("اربط الخادم وأدخل رمز الوصول أولاً");return}
    const btn=$("generateImage"),status=$("imageStatus"),result=$("imageResult");
    btn.disabled=true;btn.textContent="جارٍ التوليد…";status.textContent="قد يستغرق التوليد بعض الوقت.";result.innerHTML="";
    try{
      const data=await request("/api/images/generate",{method:"POST",body:JSON.stringify({prompt})});
      const img=document.createElement("img");img.alt="الصورة التي أنشأها JASSIM AI";img.src="data:"+data.mime_type+";base64,"+data.image_base64;result.appendChild(img);
      const link=document.createElement("a");link.href=img.src;link.download="jassim-ai-image.png";link.textContent="تنزيل الصورة";link.className="secondary image-download";result.appendChild(link);
      status.textContent="تم التوليد بواسطة "+data.model;
    }catch(e){status.textContent="تعذر التوليد: "+e.message;toast("فشل توليد الصورة")}
    finally{btn.disabled=false;btn.textContent="توليد الصورة ✦"}
  });
  $("refreshMemory").addEventListener("click",refreshMemoryDashboard);
  $("saveMemoryEntry").addEventListener("click",async()=>{
    const content=$("memoryEntry").value.trim();
    if(!content){toast("اكتب المعلومة المراد حفظها أولاً");return}
    const button=$("saveMemoryEntry");button.disabled=true;
    try{
      const data=await request("/api/memory/account",{method:"POST",body:JSON.stringify({content})});
      $("accountMemoryView").value=data.memory||"";
      $("memoryEntry").value="";
      $("memoryStatus").textContent="تم حفظ المعلومة في ذاكرة حسابك الدائمة.";
      toast("تم حفظ المعلومة");
    }catch(error){$("memoryStatus").textContent="تعذر الحفظ: "+error.message;toast("فشل حفظ الذاكرة")}
    finally{button.disabled=false}
  });
  $("clearAccountMemory").addEventListener("click",async()=>{
    if(!window.confirm("هل تريد مسح كل الذاكرة الدائمة لهذا الحساب؟"))return;
    const button=$("clearAccountMemory");button.disabled=true;
    try{
      await request("/api/memory/account",{method:"DELETE"});
      $("accountMemoryView").value="";
      $("memoryStatus").textContent="تم مسح الذاكرة الدائمة لهذا الحساب.";
      toast("تم مسح الذاكرة");
    }catch(error){$("memoryStatus").textContent="تعذر المسح: "+error.message}
    finally{button.disabled=false}
  });
  $("searchKnowledge").addEventListener("click",searchKnowledge);
  $("knowledgeQuery").addEventListener("keydown",event=>{if(event.key==="Enter"){event.preventDefault();searchKnowledge()}});
  $("loadHistory").addEventListener("click",async()=>{try{const h=await request("/api/history?conversation_id="+encodeURIComponent(state.conversation));$("historyOutput").textContent=JSON.stringify(h,null,2)}catch(e){$("historyOutput").textContent="تعذر تحميل السجل: "+e.message}});
  $("serverUrlText").textContent=state.endpoint||"لم يتم الإعداد";checkHealth();
  if(!state.token)openSettings();
})();