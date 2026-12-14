(() => {
  const $ = (id) => document.getElementById(id);
  const state = { endpoint: localStorage.getItem("jassim_endpoint") || "", token: sessionStorage.getItem("jassim_token") || "", conversation: sessionStorage.getItem("jassim_conversation") || ("web-" + Math.random().toString(36).slice(2,10)), connected: false, health: null, activeController: null, agent: "general" };
  $("conversationId").textContent = state.conversation;
  sessionStorage.setItem("jassim_conversation", state.conversation);
  function toast(message){const el=$("toast");el.textContent=message;el.classList.add("show");setTimeout(()=>el.classList.remove("show"),2600)}
  function setStatus(ok,label){state.connected=ok;$("connectionLabel").textContent=label;$("sideStatus").textContent=label;$("chatConnection").textContent=label;document.querySelectorAll(".live-dot").forEach(x=>x.classList.toggle("online",ok));$("apiStat").textContent=ok?"متصل":"غير متصل";$("apiDetail").textContent=ok?"تم فحص /health بنجاح":"تحقق من عنوان الخادم";$("step1").textContent=ok?"✓":"●"}
  function openSettings(){setupGoogleSignIn();$("accountEmail").value="";$("accountPassword").value="";$("accountStatus").textContent=state.token?"هناك جلسة حساب محفوظة في علامة التبويب هذه.":"سجّل الدخول أو أنشئ حساباً. لا تحتاج إلى رمز الخادم.";$("logoutAccount").disabled=!state.token;$("settingsDialog").showModal()}
  async function request(path,options={}){if(!state.endpoint)throw new Error("الخادم الخاص غير مكتشف بعد");const url=state.endpoint.replace(/\/$/,"")+path;const headers={...(options.body!==undefined?{"Content-Type":"application/json"}:{}),...(state.token?{"Authorization":"Bearer "+state.token}:{}),...(options.headers||{})};const controller=new AbortController();const timeout=setTimeout(()=>controller.abort(),15000);let response;try{response=await fetch(url,{...options,signal:options.signal||controller.signal,headers})}catch(error){if(error&&error.name==="AbortError")throw new Error("انتهت مهلة الاتصال بخادم JASSIM بعد 15 ثانية");const detail=error&&error.message?": "+error.message:"";throw new Error("تعذر الوصول إلى خادم JASSIM. تحقق من اتصال الإنترنت وسياسة CORS في الخادم"+detail)}finally{clearTimeout(timeout)}const data=await response.json().catch(()=>({}));if(!response.ok){const detail=data.message||data.error||data.detail;throw new Error("HTTP "+response.status+(detail?": "+detail:""))}return data}
  function updateDiagnostic(id,value){const node=$(id);if(node)node.textContent=value}
  function renderDiagnostics(h){
    const d=h.diagnostics||{};
    const labels={online:"يعمل",configured:"مهيأة",missing:"غير مهيأة / غير موجودة",reachable:"متصل",unreachable:"غير متصل",available:"متوفر",ready:"جاهز",not_ready:"غير جاهز"};
    updateDiagnostic("diagApi",labels[d.api]||"غير معروف");
    updateDiagnostic("diagAuth",labels[d.authentication]||"غير معروف");
    updateDiagnostic("diagOllama",labels[d.ollama]||"غير معروف");
    updateDiagnostic("diagModel",labels[d.model]||"غير معروف");
    updateDiagnostic("diagLoaded",d.model_loaded?"نعم · محمّل في الذاكرة":"لا · غير محمّل");
    updateDiagnostic("diagInference",labels[d.inference]||"غير معروف");
    updateDiagnostic("diagCheckedAt","آخر فحص: "+new Date().toLocaleTimeString("ar-TN"));
  }
  async function checkHealth(){if(!state.endpoint){setStatus(false,"لم يتم إعداد الخادم");$("engineStat").textContent="غير معروف";$("storageStat").textContent="—";updateDiagnostic("diagApi","لم يتم إعداد الخادم");updateDiagnostic("diagInference","لم يتم الفحص");return}try{const h=await request("/health");state.health=h;setStatus(!!h.ok,h.ok?"الخادم متصل":"الخادم غير جاهز");renderDiagnostics(h);const imageReady=!!h.image_generation_ready;const imageButton=$("generateImage");if(imageButton)imageButton.disabled=!imageReady;if($("imageStatus"))$("imageStatus").textContent=imageReady?"توليد الصور جاهز · "+(h.image_model||"FLUX"):"توليد الصور غير متاح حالياً ضمن وضع الخادم الخاص الوحيد. لن نستخدم مزوّداً خارجياً للصور.";$("engineStat").textContent=h.model||h.engine||"غير معروف";const engineDetail=h.inference_ready?"المحرك الخاص جاهز للاستدلال":(h.ollama_reachable?(h.model_ready?"النموذج متوفر لكن يلزم التحقق من المصادقة أو الجاهزية":"Ollama متصل لكن النموذج المطلوب غير موجود"):"محرك Ollama غير متاح");$("engineDetail").textContent=engineDetail;updateDiagnostic("systemEngineDetail",engineDetail);$("storageStat").textContent=h.storage||"غير معروف";$("checkedStat").textContent=new Date().toLocaleTimeString("ar-TN");$("systemEngine").textContent=h.engine||"غير معروف";$("systemStorage").textContent=h.storage||"غير معروف";$("serverUrlText").textContent=state.endpoint}catch(e){setStatus(false,"تعذر الاتصال");$("apiDetail").textContent=e.message;updateDiagnostic("diagApi","فشل الاتصال");updateDiagnostic("diagOllama","غير معلوم بسبب فشل API");updateDiagnostic("diagInference","غير جاهز");updateDiagnostic("diagCheckedAt","آخر فحص: "+new Date().toLocaleTimeString("ar-TN"));toast("فشل فحص الخادم: "+e.message)}}
  function addBubble(text,who){const box=document.createElement("div");box.className="bubble "+who;box.textContent=text; $("messages").appendChild(box); $("messages").scrollTop=$("messages").scrollHeight;return box}
  function startNewConversation(){
    state.conversation="web-"+Math.random().toString(36).slice(2,10);
    sessionStorage.setItem("jassim_conversation",state.conversation);
    $("conversationId").textContent=state.conversation;
    $("messages").replaceChildren();
    const welcome=document.createElement("div");welcome.className="welcome";
    const heading=document.createElement("b");heading.textContent="بدأت محادثة جديدة";
    const hint=document.createElement("p");hint.textContent="اكتب رسالتك للمتابعة.";
    welcome.append(heading,hint);$("messages").appendChild(welcome);
    $("chatInput").focus();
    if(!$("chatHistoryDrawer").hidden)loadConversationList();
  }
  function renderConversationList(items){
    const area=$("chatHistoryList");area.replaceChildren();
    if(!items.length){const empty=document.createElement("p");empty.className="chat-history-empty";empty.textContent="لا توجد محادثات محفوظة لهذا الحساب بعد.";area.appendChild(empty);return}
    for(const item of items){
      const row=document.createElement("div");row.className="chat-history-item";
      const open=document.createElement("button");open.type="button";open.className="chat-history-open";
      open.textContent=item.title||"محادثة جديدة";open.title=open.textContent;
      open.addEventListener("click",()=>openSavedConversation(item.conversation_id));
      const remove=document.createElement("button");remove.type="button";remove.className="chat-history-delete";
      remove.textContent="حذف";remove.setAttribute("aria-label","حذف محادثة "+(item.title||"دون عنوان"));
      remove.addEventListener("click",()=>deleteSavedConversation(item.conversation_id));
      row.append(open,remove);area.appendChild(row);
    }
  }
  async function loadConversationList(){
    const area=$("chatHistoryList");
    if(!state.token){area.textContent="سجّل الدخول لعرض المحادثات المحفوظة في حسابك.";return}
    area.textContent="جارٍ تحميل المحادثات من خادم JASSIM…";
    try{
      const data=await request("/api/conversations?limit=50");
      const items=Array.isArray(data.conversations)?data.conversations:[];
      const query=$("chatHistorySearch").value.trim().toLocaleLowerCase();
      renderConversationList(items.filter(item=>(item.title||"").toLocaleLowerCase().includes(query)));
    }catch(error){area.textContent="تعذر تحميل المحادثات: "+error.message}
  }
  async function openSavedConversation(conversationId){
    if(!conversationId)return;
    const area=$("chatHistoryList");area.setAttribute("aria-busy","true");
    try{
      const data=await request("/api/history?conversation_id="+encodeURIComponent(conversationId));
      if(!Array.isArray(data.messages))throw new Error("استجابة سجل المحادثة غير صالحة");
      state.conversation=conversationId;sessionStorage.setItem("jassim_conversation",conversationId);
      $("conversationId").textContent=conversationId;$("messages").replaceChildren();
      for(const message of data.messages)addBubble(String(message.content??""),message.role==="user"?"user":"ai");
      if(!data.messages.length){const empty=document.createElement("p");empty.className="chat-history-empty";empty.textContent="هذه المحادثة لا تحتوي على رسائل.";$("messages").appendChild(empty)}
      $("chatHistoryDrawer").hidden=true;$("chatHistoryBtn").setAttribute("aria-expanded","false");
      showView("chat");$("chatInput").focus();
    }catch(error){toast("تعذر فتح المحادثة: "+error.message)}
    finally{area.removeAttribute("aria-busy")}
  }
  async function deleteSavedConversation(conversationId){
    if(!window.confirm("هل تريد حذف هذه المحادثة نهائياً من حسابك؟"))return;
    try{
      await request("/api/conversations?conversation_id="+encodeURIComponent(conversationId),{method:"DELETE"});
      if(state.conversation===conversationId)startNewConversation();
      await loadConversationList();toast("تم حذف المحادثة.");
    }catch(error){toast("تعذر حذف المحادثة: "+error.message)}
  }
  $("chatHistoryMenuBtn").addEventListener("click",()=>{
    $("workspaceMenu").hidden=true;
    $("workspaceMenuToggle").setAttribute("aria-expanded","false");
    $("chatHistoryBtn").click();
  });
  $("settingsMenuBtn").addEventListener("click",()=>{
    $("workspaceMenu").hidden=true;
    $("workspaceMenuToggle").setAttribute("aria-expanded","false");
    $("settingsBtn").click();
  });
  $("chatHistoryBtn").addEventListener("click",()=>{
    const drawer=$("chatHistoryDrawer"),opening=drawer.hidden;
    drawer.hidden=!opening;$("chatHistoryBtn").setAttribute("aria-expanded",String(opening));
    if(opening)loadConversationList();
  });
  $("chatHistoryClose").addEventListener("click",()=>{$("chatHistoryDrawer").hidden=true;$("chatHistoryBtn").setAttribute("aria-expanded","false")});
  $("chatHistoryNew").addEventListener("click",()=>{$("chatHistoryDrawer").hidden=true;$("chatHistoryBtn").setAttribute("aria-expanded","false");startNewConversation()});
  $("chatHistorySearch").addEventListener("input",()=>loadConversationList());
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
  function renderDevelopmentTasks(tasks){
    const list=$("developmentTaskList");list.replaceChildren();
    if(!tasks.length){list.textContent="لا توجد مهام محفوظة بعد. أضف أول مهمة من النموذج أعلاه.";return}
    const labels={todo:"قيد الانتظار",in_progress:"قيد التنفيذ",blocked:"متوقفة",done:"مكتملة"};
    for(const task of tasks){
      const card=document.createElement("article");card.className="development-task-item";
      const title=document.createElement("strong");title.textContent=task.title||"مهمة دون عنوان";card.append(title);
      if(task.description){const description=document.createElement("p");description.textContent=task.description;card.append(description)}
      if(task.evidence){const evidence=document.createElement("p");evidence.textContent="الدليل: "+task.evidence;card.append(evidence)}
      const meta=document.createElement("div");meta.className="development-task-meta";
      const dates=document.createElement("span");const stamp=task.updated_at||task.created_at||"";const date=stamp?new Date(stamp):null;dates.textContent="آخر تحديث: "+(date&&!Number.isNaN(date.getTime())?date.toLocaleString("ar-TN"): "غير معروف");
      const select=document.createElement("select");select.setAttribute("aria-label","حالة المهمة: "+task.title);
      for(const value of ["todo","in_progress","blocked","done"]){const option=document.createElement("option");option.value=value;option.textContent=labels[value];select.append(option)}
      select.value=task.status;select.dataset.previous=task.status;
      select.addEventListener("change",async()=>{const next=select.value;select.disabled=true;try{await request("/api/development/tasks/"+encodeURIComponent(task.task_id),{method:"PATCH",body:JSON.stringify({status:next})});select.dataset.previous=next;$("developmentTaskStatus").textContent="تم تحديث حالة المهمة.";await loadDevelopmentTasks()}catch(error){select.value=select.dataset.previous;toast("تعذر تحديث المهمة: "+error.message)}finally{select.disabled=false}});
      meta.append(dates,select);card.append(meta);list.append(card);
    }
  }
  async function loadDevelopmentTasks(){
    const status=$("developmentTaskStatus"),list=$("developmentTaskList");
    if(!state.endpoint){status.textContent="الخادم الخاص غير مكتشف.";list.textContent="لا يمكن تحميل المهام دون اتصال بالخادم.";return}
    if(!state.token){status.textContent="سجّل الدخول إلى حساب JASSIM لعرض سجل المهام المحفوظ.";list.textContent="المهام خاصة بحسابك ولا تُعرض قبل المصادقة.";return}
    status.textContent="جارٍ تحميل سجل المهام من الخادم…";
    try{const data=await request("/api/development/tasks");const tasks=Array.isArray(data.tasks)?data.tasks:[];renderDevelopmentTasks(tasks);status.textContent="عدد المهام المحفوظة: "+tasks.length+" · تُحفظ في قاعدة بيانات حسابك."}
    catch(error){status.textContent="تعذر تحميل السجل: "+error.message;list.textContent="تحقق من جلسة الحساب واتصال الخادم."}
  }
  async function createDevelopmentTask(){
    if(!state.token){$("developmentTaskStatus").textContent="سجّل الدخول أولاً لحفظ المهام في حسابك.";openSettings();return}
    const title=$("developmentTaskTitle").value.trim();
    if(!title){toast("اكتب عنوان المهمة أولاً.");$("developmentTaskTitle").focus();return}
    const button=$("createDevelopmentTask");button.disabled=true;
    try{
      await request("/api/development/tasks",{method:"POST",body:JSON.stringify({title,description:$("developmentTaskDescription").value,evidence:$("developmentTaskEvidence").value})});
      $("developmentTaskTitle").value="";$("developmentTaskDescription").value="";$("developmentTaskEvidence").value="";
      $("developmentTaskStatus").textContent="أُضيفت المهمة وحُفظت في حسابك.";toast("تم حفظ مهمة التطوير.");await loadDevelopmentTasks();
    }catch(error){$("developmentTaskStatus").textContent="تعذر حفظ المهمة: "+error.message}
    finally{button.disabled=false}
  }
  const engineStatusLabels={queued:"في قائمة الانتظار",running:"قيد التنفيذ",succeeded:"مكتملة",failed:"فشلت"};
  function renderEngineJobs(jobs){
    const list=$("engineJobList");list.replaceChildren();
    if(!jobs.length){list.textContent="لا توجد مهام للمحرك بعد.";return}
    for(const job of jobs){
      const card=document.createElement("article");card.className="development-task-item";
      const title=document.createElement("strong");
      const opNames={"project.create":"إنشاء مشروع","scene.generate":"توليد مشهد","project.validate":"فحص المشروع","build.android":"بناء Android"};
      title.textContent=(opNames[job.operation]||job.operation)+" · "+job.project_id;
      const status=document.createElement("p");status.textContent=(engineStatusLabels[job.status]||job.status)+" · "+(Number(job.progress)||0)+"%";
      const message=document.createElement("p");message.textContent=job.message||"لا توجد تفاصيل إضافية.";
      const meta=document.createElement("div");meta.className="development-task-meta";
      const id=document.createElement("small");id.textContent="المهمة: "+job.job_id;
      const date=document.createElement("small");date.textContent=job.updated_at?new Date(job.updated_at).toLocaleString("ar-TN"):"";
      meta.append(id,date);card.append(title,status,message,meta);
      if(job.status==="succeeded"&&job.operation==="build.android"){
        const download=document.createElement("button");download.type="button";download.className="primary";download.textContent="تنزيل APK";
        download.addEventListener("click",()=>downloadEngineArtifact(job.job_id,download));card.append(download);
      }
      list.append(card);
    }
  }
  async function loadEngineJobs(){
    const status=$("engineJobStatus"),list=$("engineJobList");
    if(!state.endpoint){status.textContent="الخادم الخاص غير مكتشف.";list.textContent="لا يمكن تحميل المهام دون اتصال.";return}
    if(!state.token){status.textContent="سجّل الدخول لعرض مهام المحرك الخاصة بحسابك.";list.textContent="المهام معزولة حسب الحساب.";return}
    status.textContent="جارٍ تحميل مهام Unity…";
    try{
      const data=await request("/api/engine/jobs");
      const jobs=Array.isArray(data.jobs)?data.jobs:[];
      renderEngineJobs(jobs);
      const active=jobs.filter(x=>x.status==="queued"||x.status==="running").length;
      status.textContent="المهام: "+jobs.length+" · النشطة: "+active+" · آخر تحديث: "+new Date().toLocaleTimeString("ar-TN");
    }catch(error){status.textContent="تعذر تحميل مهام المحرك: "+error.message;list.textContent="تحقق من تسجيل الدخول واتصال الخادم."}
  }
  async function createEngineJob(){
    if(!state.token){$("engineJobStatus").textContent="سجّل الدخول أولاً لإنشاء مهمة.";openSettings();return}
    const projectId=$("engineProjectId").value.trim(),operation=$("engineOperation").value;
    if(!/^[A-Za-z0-9_-]{1,64}$/.test(projectId)){toast("معرّف المشروع يجب أن يتكون من أحرف وأرقام وشرطة فقط.");return}
    let payload={};
    const raw=$("enginePayload").value.trim();
    if(raw){try{payload=JSON.parse(raw)}catch(_){$("engineJobStatus").textContent="بيانات JSON غير صالحة. أصلحها قبل الإرسال.";return}}
    if(!payload||Array.isArray(payload)||typeof payload!=="object"){$("engineJobStatus").textContent="يجب أن تكون بيانات المهمة كائن JSON.";return}
    const button=$("submitEngineJob");button.disabled=true;
    try{
      const data=await request("/api/engine/jobs",{method:"POST",body:JSON.stringify({project_id:projectId,operation,payload})});
      $("engineJobStatus").textContent="تم إنشاء المهمة "+(data.job&&data.job.job_id||"")+" وإضافتها إلى الطابور.";
      toast("تم إرسال المهمة إلى محرك Unity.");
      await loadEngineJobs();
    }catch(error){$("engineJobStatus").textContent="تعذر إنشاء المهمة: "+error.message}
    finally{button.disabled=false}
  }
  async function downloadEngineArtifact(jobId,button){
    if(!state.token||!state.endpoint){toast("انتهت جلسة الحساب أو الخادم غير متصل.");return}
    button.disabled=true;button.textContent="جارٍ تجهيز التنزيل…";
    try{
      const response=await fetch(state.endpoint.replace(/\/$/,"")+"/api/engine/jobs/"+encodeURIComponent(jobId)+"/artifact",{headers:{"Authorization":"Bearer "+state.token},cache:"no-store"});
      if(!response.ok){const problem=await response.json().catch(()=>({}));throw new Error(problem.error||("HTTP "+response.status))}
      const blob=await response.blob(),url=URL.createObjectURL(blob),link=document.createElement("a");
      link.href=url;link.download="jassim-"+jobId+".apk";document.body.appendChild(link);link.click();link.remove();URL.revokeObjectURL(url);
      toast("بدأ تنزيل ملف APK.");
    }catch(error){toast("تعذر تنزيل APK: "+error.message)}
    finally{button.disabled=false;button.textContent="تنزيل APK"}
  }
  $("submitEngineJob").addEventListener("click",createEngineJob);
  $("refreshEngineJobs").addEventListener("click",loadEngineJobs);

  function showView(id){document.querySelectorAll(".view").forEach(x=>x.classList.toggle("active",x.id===id));document.querySelectorAll(".nav").forEach(x=>x.classList.toggle("active",x.dataset.view===id));document.querySelectorAll(".bottom-nav [data-view]").forEach(x=>x.classList.toggle("active",x.dataset.view===id));const workspaceMenu=$("workspaceMenu");if(workspaceMenu)workspaceMenu.hidden=true;const workspaceToggle=$("workspaceMenuToggle");if(workspaceToggle)workspaceToggle.setAttribute("aria-expanded","false");const names={overview:"تحليل البيانات",chat:"الدردشة الذكية",memory:"قاعدة المعرفة ومركز الملفات",images:"استوديو الصور",systems:"إدارة النظام",agents:"الوكلاء الذكيون",favorites:"المفضلة",engine:"محرك Unity والبناء"};const pageTitle=$("pageTitle");if(pageTitle)pageTitle.textContent=names[id]||"JASSIM AI";if(id==="memory")refreshMemoryDashboard();if(id==="systems")loadDevelopmentTasks();if(id==="engine")loadEngineJobs();if(id==="overview")checkHealth();if(id==="agents"){}if(id==="connectors")loadConnectors();if(id==="favorites")renderFavorites()}
  $("refreshDevelopmentTasks").addEventListener("click",loadDevelopmentTasks);
  $("createDevelopmentTask").addEventListener("click",createDevelopmentTask);
  document.querySelectorAll("[data-view]").forEach(b=>b.addEventListener("click",()=>showView(b.dataset.view)));
  $("workspaceMenuToggle").addEventListener("click",()=>{
    const menu=$("workspaceMenu"),opening=menu.hidden;
    menu.hidden=!opening;
    $("workspaceMenuToggle").setAttribute("aria-expanded",String(opening));
  });
  document.addEventListener("click",event=>{
    const menu=$("workspaceMenu"),toggle=$("workspaceMenuToggle");
    if(menu&&!menu.hidden&&!menu.contains(event.target)&&!toggle.contains(event.target)){
      menu.hidden=true;toggle.setAttribute("aria-expanded","false");
    }
  });
  document.querySelectorAll("[data-open]").forEach(b=>b.addEventListener("click",()=>showView(b.dataset.open)));
  document.querySelectorAll("[data-prompt]").forEach(b=>b.addEventListener("click",()=>{showView("chat");state.agent=b.dataset.agent||"general";if(state.agent!=="general")toast("تم تفعيل "+(b.dataset.agentLabel||"الوكيل المتخصص")+" لهذه الرسالة.");const field=$("chatInput");field.value=b.dataset.prompt||"";field.focus();field.dispatchEvent(new Event("input",{bubbles:true}));}));
  document.querySelectorAll("[data-focus]").forEach(b=>b.addEventListener("click",()=>{const id=b.dataset.focus;setTimeout(()=>{const target=$(id);if(target){target.scrollIntoView({behavior:"smooth",block:"center"});if(target.focus)target.focus();if(id==="historyOutput")$("loadHistory").click();}},80)}));
  $("rocketBtn").addEventListener("click",()=>{showView("chat");$("chatInput").value="أريد بدء مهمة جديدة. ساعدني في تحديد الهدف والخطوات ثم تنفيذ ما تسمح به قدرات خادم JASSIM."; $("chatInput").focus()});
  $("notificationsBtn").addEventListener("click",()=>toast("حالة الخادم: "+($("connectionLabel").textContent||"غير معروفة")+" · لا توجد إشعارات مستقلة مهيأة."));
  function getFavorites(){try{return JSON.parse(localStorage.getItem("jassim_favorite_prompts")||"[]").filter(x=>typeof x==="string")}catch(_){return []}}
  function renderFavorites(){
    const area=$("favoritesList");if(!area)return;area.replaceChildren();
    const items=getFavorites();
    if(!items.length){area.textContent="لا توجد طلبات محفوظة بعد. اكتب طلباً في المحادثة واضغط ☆ لحفظه.";return}
    items.forEach((item,index)=>{const row=document.createElement("div");row.className="favorite-row";const open=document.createElement("button");open.type="button";open.textContent=item;open.addEventListener("click",()=>{showView("chat");$("chatInput").value=item;$("chatInput").focus()});const remove=document.createElement("button");remove.type="button";remove.textContent="حذف";remove.addEventListener("click",()=>{const next=getFavorites();next.splice(index,1);localStorage.setItem("jassim_favorite_prompts",JSON.stringify(next));renderFavorites()});row.append(open,remove);area.append(row)});
  }
  $("plusMenuBtn").addEventListener("click",()=>{
    const menu=$("composerPlusMenu"),opening=menu.hidden;
    menu.hidden=!opening;$("plusMenuBtn").setAttribute("aria-expanded",String(opening));
  });
  document.addEventListener("click",event=>{
    const menu=$("composerPlusMenu"),toggle=$("plusMenuBtn");
    if(menu&&!menu.hidden&&!menu.contains(event.target)&&!toggle.contains(event.target)){
      menu.hidden=true;toggle.setAttribute("aria-expanded","false");
    }
  });
  function closeComposerMenu(){
    $("composerPlusMenu").hidden=true;
    $("plusMenuBtn").setAttribute("aria-expanded","false");
  }
  $("attachFileBtn").addEventListener("click",()=>{closeComposerMenu();$("chatAttachment").click()});
  $("openImageStudio").addEventListener("click",()=>{closeComposerMenu();showView("images")});
  const voiceButton=$("voiceInputBtn");
  const SpeechRecognition=window.SpeechRecognition||window.webkitSpeechRecognition;
  if(!SpeechRecognition){
    window.jassimNativeVoiceResult=text=>{
      const value=String(text||"").trim();if(!value)return;
      const field=$("chatInput"),separator=field.value.trim()?" ":"";
      field.value+=separator+value;field.dispatchEvent(new Event("input",{bubbles:true}));field.focus();
      voiceButton.classList.remove("voice-active");toast("أُضيف النص المُملَى إلى رسالتك.");
    };
    window.jassimNativeVoiceError=message=>{
      voiceButton.classList.remove("voice-active");toast(String(message||"تعذر التعرف على الكلام."));
    };
    if(window.JASSIMNative&&typeof window.JASSIMNative.startVoiceRecognition==="function"){
      $("voiceInputBtn").addEventListener("click",()=>{
        voiceButton.classList.add("voice-active");
        try{window.JASSIMNative.startVoiceRecognition()}catch(error){voiceButton.classList.remove("voice-active");toast("تعذر تشغيل الكتابة بالصوت: "+error.message)}
      });
    }else{
      $("voiceInputBtn").addEventListener("click",()=>toast("الكتابة بالصوت غير مدعومة في هذا المتصفح."));
      voiceButton.title="التعرف على الكلام غير مدعوم في هذا المتصفح";
    }
  }else{
    let recognition=null,listening=false;
    $("voiceInputBtn").addEventListener("click",()=>{
      if(listening){recognition.stop();return}
      recognition=new SpeechRecognition();
      recognition.lang="ar-TN";recognition.continuous=true;recognition.interimResults=true;
      recognition.onstart=()=>{listening=true;voiceButton.classList.add("voice-active");voiceButton.setAttribute("aria-label","إيقاف الكتابة بالصوت");toast("استمع الآن… تحدث لإملاء رسالتك.")};
      recognition.onresult=event=>{
        let finalText="",interimText="";
        for(let i=event.resultIndex;i<event.results.length;i++){
          const part=event.results[i][0].transcript;
          if(event.results[i].isFinal)finalText+=part;else interimText+=part;
        }
        if(finalText){
          const field=$("chatInput"),separator=field.value.trim()?" ":"";
          field.value+=separator+finalText.trim();field.dispatchEvent(new Event("input",{bubbles:true}));
        }
        voiceButton.title=interimText?"جارٍ التعرف: "+interimText:"الكتابة بالصوت";
      };
      recognition.onerror=event=>toast(event.error==="not-allowed"?"لم تسمح للمتصفح باستخدام الميكروفون.":"تعذر التعرف على الكلام: "+event.error);
      recognition.onend=()=>{listening=false;voiceButton.classList.remove("voice-active");voiceButton.setAttribute("aria-label","الكتابة بالصوت");voiceButton.title="الكتابة بالصوت"};
      try{recognition.start()}catch(error){toast("تعذر تشغيل الميكروفون: "+error.message)}
    });
  }
  $("chatAttachment").addEventListener("change",async event=>{
    const file=event.target.files&&event.target.files[0];if(!file)return;
    const name=file.name.toLowerCase();
    if(!(name.endsWith(".txt")||name.endsWith(".md")||name.endsWith(".markdown")||name.endsWith(".csv")||name.endsWith(".json"))){toast("المرفقات المدعومة حالياً: TXT وMarkdown وCSV وJSON.");event.target.value="";return}
    if(file.size>30000){toast("الملف أكبر من 30 كيلوبايت. أضفه إلى قاعدة المعرفة من مركز الملفات.");event.target.value="";return}
    try{
      const content=await file.text();
      if(!content.trim())throw new Error("الملف فارغ");
      const field=$("chatInput"),prefix=field.value.trim(),attachment="\n\n[مرفق: "+file.name+"]\n"+content.slice(0,6000);
      const next=(prefix?prefix+"\n\n":"")+"اقرأ المرفق النصي التالي واستخدم محتواه في الإجابة:\n"+attachment;
      if(next.length>8000)throw new Error("المرفق يتجاوز سعة رسالة المحادثة. اختصره أو أضفه إلى قاعدة المعرفة.");
      field.value=next;field.focus();field.dispatchEvent(new Event("input",{bubbles:true}));toast("أُرفق الملف النصي في الرسالة. اضغط إرسال لإرساله إلى خادم JASSIM.");
    }catch(error){toast("تعذر إرفاق الملف: "+error.message)}
    finally{event.target.value=""}
  });
  $("openImageStudio").addEventListener("click",()=>showView("images"));
  $("savePromptBtn").addEventListener("click",()=>{closeComposerMenu();const value=$("chatInput").value.trim();if(!value){toast("اكتب طلباً أولاً لحفظه في المفضلة.");return}const items=getFavorites();if(items.includes(value)){toast("هذا الطلب محفوظ بالفعل.");return}items.unshift(value);localStorage.setItem("jassim_favorite_prompts",JSON.stringify(items.slice(0,30)));$("chatInput").value="";toast("حُفظ الطلب في مفضلات هذا الجهاز.");});
  $("clearFavorites").addEventListener("click",()=>{localStorage.removeItem("jassim_favorite_prompts");renderFavorites();});
  $("bottomSettings").addEventListener("click",openSettings);


  $("settingsBtn").addEventListener("click",openSettings);$("heroConnect").addEventListener("click",openSettings);$("systemSettings").addEventListener("click",openSettings);$("refreshBtn").addEventListener("click",checkHealth);
  const profileAvatar=document.querySelector(".profile-avatar");
  if(profileAvatar){
    const replaceBrokenAvatar=()=>{
      if(!profileAvatar.isConnected)return;
      const fallback=document.createElement("span");
      fallback.className="profile-avatar avatar-fallback";
      fallback.textContent="S";
      fallback.setAttribute("role","img");
      fallback.setAttribute("aria-label","صورة الحساب غير متاحة");
      profileAvatar.replaceWith(fallback);
    };
    profileAvatar.addEventListener("error",replaceBrokenAvatar,{once:true});
    if(profileAvatar.complete&&profileAvatar.naturalWidth===0)replaceBrokenAvatar();
  }

  let googleClientId="",googleButtonReady=false;
  async function setupGoogleSignIn(){
    const host=$("googleSignInButton"),hint=$("googleSignInHint");
    if(!host||googleButtonReady)return;
    try{
      const cfg=await fetch(state.endpoint.replace(/\/$/,"")+"/api/auth/config",{cache:"no-store"}).then(r=>r.json());
      googleClientId=cfg.google_client_id||"";
      if(!googleClientId){hint.textContent="تسجيل Google يحتاج إعداداً مرة واحدة على الخادم.";return}
      const render=()=>{
        if(!window.google?.accounts?.id){setTimeout(render,250);return}
        window.google.accounts.id.initialize({client_id:googleClientId,callback:handleGoogleCredential,auto_select:false,cancel_on_tap_outside:true});
        window.google.accounts.id.renderButton(host,{type:"standard",theme:"filled_blue",size:"large",shape:"pill",text:"continue_with",locale:"ar",width:320});
        googleButtonReady=true;hint.textContent="اختر حساب Google للمتابعة تلقائياً.";
      };
      render();
    }catch(error){hint.textContent="تعذر تحميل تسجيل Google حالياً."}
  }
  async function handleGoogleCredential(response){
    const hint=$("googleSignInHint"),button=$("loginAccount");
    if(!response?.credential){hint.textContent="لم يصل إثبات حساب Google.";return}
    button.disabled=true;hint.textContent="جارٍ التحقق من حساب Google…";
    try{
      const result=await fetch(state.endpoint.replace(/\/$/,"")+"/api/auth/google",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({credential:response.credential})});
      const data=await result.json();
      if(!result.ok)throw new Error(data.error||("HTTP "+result.status));
      if(!data.token||!data.token.startsWith("jss_"))throw new Error("لم يُرجع الخادم جلسة صالحة");
      state.token=data.token;sessionStorage.setItem("jassim_token",state.token);
      $("settingsDialog").close();toast("تم تسجيل الدخول باستخدام Google");await checkHealth();
    }catch(error){hint.textContent="تعذر تسجيل الدخول: "+error.message}
    finally{button.disabled=false}
  }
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
  const passwordToggle=$("toggleAccountPassword");
  if(passwordToggle)passwordToggle.addEventListener("click",()=>{
    const field=$("accountPassword"),show=field.type==="password";
    field.type=show?"text":"password";
    passwordToggle.setAttribute("aria-label",show?"إخفاء كلمة المرور":"إظهار كلمة المرور");
    passwordToggle.textContent=show?"◎":"◉";
  });
  $("loginAccount").addEventListener("click",()=>authenticateAccount("login"));
  $("registerAccount").addEventListener("click",()=>authenticateAccount("register"));
  $("logoutAccount").addEventListener("click",async()=>{
    if(!state.token)return;
    try{await request("/api/auth/logout",{method:"POST",body:"{}"})}catch(_){}
    state.token="";sessionStorage.removeItem("jassim_token");toast("تم تسجيل الخروج");openSettings();
  });
  document.querySelectorAll(".suggestion-chips [data-prompt]").forEach(button=>{
    button.addEventListener("click",()=>{
      $("chatInput").value=button.dataset.prompt||"";
      $("chatInput").focus();
      $("chatInput").dispatchEvent(new Event("input",{bubbles:true}));
    });
  });
  $("chatInput").addEventListener("input",()=>{
    const field=$("chatInput");field.style.height="auto";field.style.height=Math.min(field.scrollHeight,150)+"px";
  });
  $("chatInput").addEventListener("keydown",event=>{
    if(event.key==="Enter"&&!event.shiftKey&&!event.isComposing){
      event.preventDefault();$("chatForm").requestSubmit();
    }
  });
  $("chatForm").addEventListener("submit",async e=>{
    e.preventDefault();
    if(state.activeController){state.activeController.abort();return}
    const message=$("chatInput").value.trim();if(!message)return;
    $("chatInput").value="";addBubble(message,"user");
    // Authentication is the first gate for chat submission, even when the
    // private runtime has not yet been provisioned. This keeps account setup
    // discoverable instead of presenting a server-configuration dead end.
    if(!state.token){
      addBubble("يلزم تسجيل الدخول قبل إرسال الرسائل. سجّل الدخول أو أنشئ حساباً للمتابعة.","ai");
      openSettings();
      return;
    }
    if(!state.endpoint){addBubble("اربط خادم JASSIM من زر الإعدادات أولاً.","ai");return}
    const btn=e.submitter||$("chatForm").querySelector('button[type="submit"]');
    const controller=new AbortController();state.activeController=controller;
    btn.disabled=false;btn.textContent="إيقاف ■";btn.classList.add("stop-active");
    const answerBubble=addBubble("","ai");let received=false,done=false;
    try{
      const agent=state.agent;state.agent="general";
      const response=await fetch(state.endpoint.replace(/[/]+$/,"")+"/api/chat/stream",{
        method:"POST",signal:controller.signal,
        headers:{"Content-Type":"application/json","Accept":"text/event-stream","Authorization":"Bearer "+state.token},
        body:JSON.stringify({message,conversation_id:state.conversation,agent})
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
    }finally{state.activeController=null;btn.textContent="إرسال ↑";btn.classList.remove("stop-active");btn.disabled=false;if(!$("chatHistoryDrawer").hidden)loadConversationList()}
  });
  $("clearChat").addEventListener("click",startNewConversation);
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
  
  async function importKnowledgeFile(){
    const picker=$("knowledgeFile"),file=picker.files&&picker.files[0],status=$("knowledgeImportStatus"),button=$("importKnowledgeFile");
    if(!file){status.textContent="اختر ملف TXT أو Markdown أولاً.";return}
    const lowerName=file.name.toLowerCase();
    const allowed=lowerName.endsWith(".txt")||lowerName.endsWith(".md")||lowerName.endsWith(".markdown");
    if(!allowed){status.textContent="نوع الملف غير مدعوم. استخدم TXT أو Markdown.";return}
    if(file.size>60000){status.textContent="الملف أكبر من الحد المسموح (60 كيلوبايت).";return}
    button.disabled=true;status.textContent="جارٍ قراءة الملف وإضافته إلى قاعدة المعرفة…";
    try{
      const content=await file.text();
      const bytes=new TextEncoder().encode(content).length;
      if(!content.trim()){throw new Error("الملف فارغ")}
      if(content.length>30000||bytes>60000){throw new Error("محتوى الملف يتجاوز الحد الآمن")}
      const dot=file.name.lastIndexOf(".");
      const cleanName=(dot>0?file.name.slice(0,dot):file.name).slice(0,120)||"مستند نصي";
      const sourceKey="uploads/"+encodeURIComponent(file.name).slice(0,180);
      const payload={source_key:sourceKey,title:cleanName,content,language:"und",
        metadata:{kind:"user_upload",file_name:file.name,file_type:lowerName.split(".").pop(),size_bytes:file.size}};
      const serialized=JSON.stringify(payload);
      if(new TextEncoder().encode(serialized).length>64000){throw new Error("الملف كبير جداً بعد ترميزه لإرساله بأمان")}
      const data=await request("/api/knowledge/documents",{method:"POST",body:serialized});
      status.textContent=(data.action==="added"?"أُضيف الملف إلى":"حُدّث الملف في")+" معرفة حسابك بنجاح.";
      picker.value="";
      await loadKnowledgeStats();
      $("knowledgeQuery").value=cleanName;
      await searchKnowledge();
    }catch(error){status.textContent="تعذر استيراد الملف: "+error.message}
    finally{button.disabled=false}
  }
  $("importKnowledgeFile").addEventListener("click",importKnowledgeFile);
  $("searchKnowledge").addEventListener("click",searchKnowledge);
  $("knowledgeQuery").addEventListener("keydown",event=>{if(event.key==="Enter"){event.preventDefault();searchKnowledge()}});
  $("loadHistory").addEventListener("click",async()=>{try{const h=await request("/api/history?conversation_id="+encodeURIComponent(state.conversation));$("historyOutput").textContent=JSON.stringify(h,null,2)}catch(e){$("historyOutput").textContent="تعذر تحميل السجل: "+e.message}});
  async function loadConnectors(){
    const area=$("connectorCatalog");if(!area)return;
    area.textContent="جارٍ تحميل الموصلات…";
    try{
      const data=await request("/api/connectors");
      area.replaceChildren();
      for(const item of (data.connectors||[])){
        const card=document.createElement("article");card.className="connector-card";card.dataset.connectorId=item.id||"";
        const name=document.createElement("strong");name.textContent=item.name||item.id;
        const category=document.createElement("span");category.className="connector-category";category.textContent=item.category||"مصدر";
        const description=document.createElement("p");description.textContent=item.description||"";
        const auth=document.createElement("small");auth.textContent=item.auth||"";
        const status=document.createElement("small");status.className="connector-enabled";status.dataset.connectorStatus="true";status.textContent=item.enabled?"نقطة الاتصال مهيأة · لم يُختبر المصدر بعد":"غير مفعّل";
        card.append(name,category,description,auth,status);area.appendChild(card);
      }
    }catch(error){area.textContent="تعذر تحميل الموصلات: "+error.message}
  }
  async function runConnector(){
    const button=$("runConnector"),status=$("connectorStatus"),results=$("connectorResults");
    const connector=$("connectorSelect").value,query=$("connectorQuery").value.trim();
    if(!query){status.textContent="اكتب موضوعاً أو اسم مدينة أولاً.";return}
    button.disabled=true;status.textContent="جارٍ الاتصال بالمصدر العام…";results.replaceChildren();
    try{
      const data=await request("/api/connectors/run",{method:"POST",body:JSON.stringify({connector,query})});
      const result=data.result||{};
      if(connector==="open_meteo"){
        const current=result.current||{},units=result.units||{},daily=result.daily||{};
        const summary=document.createElement("p");summary.textContent=(result.location||query)+" · الحرارة "+(current.temperature_2m??"—")+(units.temperature_2m||"")+" · المحسوسة "+(current.apparent_temperature??"—")+(units.apparent_temperature||"")+" · الرياح "+(current.wind_speed_10m??"—")+(units.wind_speed_10m||"");
        results.appendChild(summary);
        if(daily.time){const forecast=document.createElement("p");forecast.textContent="توقعات الأيام: "+daily.time.map((day,i)=>day+": "+(daily.temperature_2m_min||[])[i]+"° إلى "+(daily.temperature_2m_max||[])[i]+"°").join(" | ");results.appendChild(forecast)}
      }else{
        const items=result.results||[];
        if(!items.length){results.textContent="لم يعثر المصدر على نتائج.";status.textContent="نجح الاتصال بالمصدر، لكن لم توجد نتائج مطابقة.";const card=document.querySelector(`[data-connector-id="${connector}"]`);const badge=card&&card.querySelector("[data-connector-status]");if(badge)badge.textContent="اتصال ناجح · لا نتائج";return}
        for(const item of items){
          const card=document.createElement("article");card.className="connector-result";
          const title=document.createElement("strong");title.textContent=item.title||"نتيجة";
          const snippet=document.createElement("p");snippet.textContent=item.snippet||"";
          card.append(title,snippet);
          if(item.url){const link=document.createElement("a");link.href=item.url;link.target="_blank";link.rel="noopener noreferrer";link.textContent="فتح المصدر";card.appendChild(link)}
          results.appendChild(card);
        }
      }
      const card=document.querySelector(`[data-connector-id="${connector}"]`);const badge=card&&card.querySelector("[data-connector-status]");if(badge)badge.textContent="نجح الاتصال · "+new Date().toLocaleTimeString("ar-TN");
      status.textContent="اكتمل الاتصال بالمصدر: "+connector;
    }catch(error){const card=document.querySelector(`[data-connector-id="${connector}"]`);const badge=card&&card.querySelector("[data-connector-status]");if(badge)badge.textContent="فشل آخر اختبار · "+new Date().toLocaleTimeString("ar-TN");status.textContent="تعذر تشغيل الموصل: "+error.message}
    finally{button.disabled=false}
  }
  $("runConnector").addEventListener("click",runConnector);
  $("connectorQuery").addEventListener("keydown",event=>{if(event.key==="Enter"){event.preventDefault();runConnector()}});
  async function discoverPrivateServer(){
    if(state.endpoint)return true;
    try{
      const response=await fetch("./connection.json",{cache:"no-store"});
      if(!response.ok)throw new Error("تعذر قراءة سجل اتصال JASSIM");
      const registry=await response.json();
      const candidate=String(registry.url||"").trim().replace(/\/$/,"");
      if(!["configured","online"].includes(registry.status)||!candidate.startsWith("https://"))throw new Error("الخادم الخاص غير منشور");
      state.endpoint=candidate;localStorage.setItem("jassim_endpoint",candidate);return true;
    }catch(error){$("serverUrlText").textContent="الخادم الخاص غير مكتشف";setStatus(false,"تعذر اكتشاف الخادم الخاص");$("apiDetail").textContent=error.message;return false}
  }
  async function bootDashboard(){
    await discoverPrivateServer();
    $("serverUrlText").textContent=state.endpoint||"الخادم الخاص غير متاح";
    await checkHealth();
    // Keep the Supercomputer dashboard visible on first launch. Authentication is requested only when a protected action is used or the account control is opened.
  }
  bootDashboard();
  // Refresh server and private Ollama health while the dashboard remains visible.
  window.setInterval(()=>{if(document.visibilityState==="visible")checkHealth()},30000);
  window.setInterval(()=>{if(document.visibilityState==="visible"&&document.getElementById("engine")?.classList.contains("active"))loadEngineJobs()},10000);
})();