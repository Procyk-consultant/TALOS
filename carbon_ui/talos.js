// © 2026 P. Procyk. All rights reserved.
// Proprietary and confidential intellectual property of P. Procyk.
// Unauthorized copying or distribution of this file, via any medium, is strictly prohibited.
"use strict";
const $=s=>document.querySelector(s), $$=s=>Array.from(document.querySelectorAll(s));
let host=null, state=null, language="en", translations={}, current="collection", paused=false;
const extraFR={
"Preferences":"Pr\u00e9f\u00e9rences","Required for online backup only.":"Requise pour la sauvegarde en ligne seulement.",
"Authentication":"Authentification",
"File selection":"S\u00e9lection des fichiers","Backup configuration":"Configuration de sauvegarde","Activity & diagnostics":"Activit\u00e9 et journaux",
"Skip to content":"Aller au contenu","The eternal curator":"Le conservateur éternel",
"Knowledge preservation / local-first":"Préservation des connaissances / locale",
"Pause motion":"Suspendre les animations","Resume motion":"Reprendre les animations",
"Workspace":"Espace de travail","Collection":"Collecte","System":"Système",
"Settings & access":"Préférences et accès","Local archive":"Archives locales","Open folder":"Ouvrir le dossier",
"TALOS / Collection engine":"TALOS / Moteur de collecte","Execution status":"État de l’exécution",
"Start backup":"Démarrer la sauvegarde","01 / Configuration":"01 / Configuration",
"Configure":"Configurer","Collection access":"Accès à la collecte",
"Use the existing native access controls. Credentials never enter this web interface.":"Utilisez les contrôles d’accès natifs existants. Les identifiants ne transitent jamais par cette interface web.",
"Open native access controls":"Ouvrir les contrôles d’accès natifs",
"Open local archive":"Ouvrir les archives locales","View activity and diagnostics":"Afficher l’activité et les journaux",
"Diagnostics":"Journaux","Language and appearance are saved locally.":"La langue et l’apparence sont enregistrées localement.",
"Ready":"Prêt","Running":"En cours","Paused":"En pause","Connecting…":"Connexion…","Unavailable":"Indisponible",
"Backup progress":"Progression de la sauvegarde","Activity log":"Journal d’activité","Toggle navigation":"Réduire ou développer la navigation",
"Configure and preserve your knowledge.":"Configurez la préservation de vos connaissances.",
"Choose the file types to preserve.":"Choisissez les types de fichiers à préserver.",
"Configure the existing daily backup schedule.":"Configurez l’horaire de sauvegarde quotidien existant.",
"Review operational events and export support logs.":"Consultez les événements et exportez les journaux d’assistance.",
"Manage interface preferences, support and access.":"Gérez les préférences, l’assistance et les accès.",
"Toggle navigation":"Réduire ou développer la navigation","Selected":"Sélectionnés","file types selected":"types de fichiers sélectionnés",
"Native interface":"Interface native","No activity recorded yet.":"Aucune activité enregistrée pour le moment."
};
const pages={collection:["Collection","Configure and preserve your knowledge."],files:["File selection","Choose the file types to preserve."],schedule:["Daily backup","Configure the existing daily backup schedule."],diagnostics:["Diagnostics","Review operational events and export support logs."],settings:["Settings & access","Manage interface preferences, support and access."]};
function tr(s){return language==="fr"?(extraFR[s]||translations[s]||s):s}
function text(el,value){if(el&&el.textContent!==String(value??""))el.textContent=value??""}
function setPage(page,focus=true){
 if(!pages[page])return;current=page;$("#dashboard").dataset.page=page;$("#hero").dataset.page=page;
 $$("[data-view]").forEach(e=>e.hidden=e.dataset.view!==page);
 $$("button[data-page]").forEach(e=>{const active=e.dataset.page===page;e.classList.toggle("active",active);if(active)e.setAttribute("aria-current","page");else e.removeAttribute("aria-current")});
 text($("#page-title"),tr(pages[page][0]));text($("#page-subtitle"),tr(pages[page][1]));
 if(focus){$("#main").scrollTop=0;$("#main").focus({preventScroll:true})}
}
function localize(){
 document.documentElement.lang=language;
 $$("[data-t]").forEach(e=>text(e,tr(e.dataset.t)));
 $$("[aria-label][data-original-label]").forEach(e=>e.setAttribute("aria-label",tr(e.dataset.originalLabel)));
 $$("button[data-page]").forEach(e=>{const label=tr(pages[e.dataset.page][0]);e.setAttribute("aria-label",label);e.title=label});
 text($("#motion"),tr(paused?"Resume motion":"Pause motion"));
 const folder=$(".rail-bottom button");folder.title=tr("Open folder");folder.setAttribute("aria-label",folder.title);
 if(state){Array.from($("#mode").options).forEach(o=>text(o,tr(o.value)));$$("[data-file-caption]").forEach(e=>text(e,tr(e.dataset.fileCaption)))}
 setPage(current,false);updateFilters();renderStatus();
}
function setField(id,value){const e=$(id);if(document.activeElement!==e&&String(e.value)!==String(value??""))e.value=value??""}
function config(){return {mode:$("#mode").value,count:$("#count").value,conversation:$("#conversation").value,schedule:$("#schedule").value,files:$$("[data-file]").filter(e=>e.checked).map(e=>e.dataset.file)}}
function send(action="configure"){if(host)host.command(action,JSON.stringify(config()));}
function updateFilters(){
 const total=$$("[data-file]").length, selected=$$("[data-file]:checked").length;
 text($("#filter-summary"),selected+" / "+total+" "+tr("file types selected"));text($("#selected-count"),selected+" / "+total);
}
function modeChanged(){const kind=state?.modes?.find(x=>x.label===$("#mode").value)?.id;
 $("#count").disabled=kind!=="latest250";$("#conversation").disabled=kind!=="single";
 const selectable=["full","latest250","single"].includes(kind);
 $$("[data-file]").forEach(e=>e.disabled=!selectable);$("#select-all").disabled=!selectable;$("#select-none").disabled=!selectable;
}
function renderStatus(){
 if(!state)return;
 text($("#runtime-status"),tr(state.running?(state.paused?"Paused":"Running"):"Ready"));
 text($("#progress-text"),state.progressDisplay||"—");text($("#status-text"),state.statusDisplay||"—");
 const max=Math.max(1,Number(state.maximum)||1),value=Math.max(0,Math.min(max,Number(state.value)||0));$("#progress").max=max;$("#progress").value=value;
 $("#meter-bar").style.width=(100*value/max)+"%";$(".execution").dataset.running=String(state.running);
 for(const action of ["start","pause","resume","stop"])$("#"+action).disabled=!state.controls[action];
 const log=$("#log"), prior=log.textContent,follow=log.scrollHeight-log.scrollTop-log.clientHeight<30;
 text(log,state.log||tr("No activity recorded yet."));if(follow&&prior!==log.textContent)log.scrollTop=log.scrollHeight;
}
function sync(raw){
 const next=JSON.parse(raw),first=!state;state=next;
 if(first){
  translations=next.translations;language=next.language;$("#lang").value=language;$("#theme").value=next.theme;document.body.dataset.theme=next.theme;
  for(const m of next.modes){const o=document.createElement("option");o.value=m.label;o.textContent=tr(m.label);$("#mode").append(o)}
  for(const item of next.fileTypes){const l=document.createElement("label");l.className="filter";const box=document.createElement("input");box.type="checkbox";box.dataset.file=item.key;box.addEventListener("change",()=>{updateFilters();send()});const span=document.createElement("span");span.dataset.fileCaption=item.caption;text(span,tr(item.caption));l.append(box,span);$("#file-types").append(l)}
 }
 setField("#mode",next.mode);setField("#count",next.count);setField("#conversation",next.conversation);setField("#schedule",next.schedule);
 $$("[data-file]").forEach(e=>e.checked=next.files.includes(e.dataset.file));
 modeChanged();updateFilters();if(first)localize();renderStatus();
}
const info={
"About":["TALOS is a local-first conversation and file archival utility by Cognitive Industries.","Development build — not a public release."],
"Contact us":["Support and product inquiries"],
"Privacy":["Data is saved to the local archive. Online collection contacts the configured source. Review support logs before sharing."],
"License":["© 2026 P. Procyk. All rights reserved.","Proprietary and confidential intellectual property of P. Procyk.\nUnauthorized copying or distribution of this file, via any medium, is strictly prohibited.","No public license is granted."]
};
let priorFocus=null;
function openInfo(section){const d=$("#info");priorFocus=document.activeElement;text($("#info-title"),tr(section));$("#info-body").replaceChildren();for(const line of info[section]||[]){const p=document.createElement("p");text(p,tr(line));$("#info-body").append(p)}d.showModal();$("#info-close").focus()}
$("#info-close").onclick=()=>$("#info").close();$("#info").addEventListener("click",e=>{if(e.target===$("#info"))$("#info").close()});$("#info").addEventListener("close",()=>priorFocus?.focus());
document.addEventListener("click",e=>{const b=e.target.closest("button");if(!b||b.disabled)return;if(b.dataset.page)setPage(b.dataset.page);if(b.dataset.go)setPage(b.dataset.go);if(b.dataset.info)openInfo(b.dataset.info);if(b.dataset.action)send(b.dataset.action)});
$("#collapse").onclick=()=>{const collapsed=$("#shell").classList.toggle("collapsed");$("#collapse").setAttribute("aria-expanded",String(!collapsed))};
$("#motion").onclick=()=>{paused=!paused;document.body.classList.toggle("paused",paused);$("#motion").setAttribute("aria-pressed",String(paused));text($("#motion"),tr(paused?"Resume motion":"Pause motion"))};
$("#lang").onchange=()=>{language=$("#lang").value;localize();if(host)host.preferences(language,$("#theme").value)};
$("#theme").onchange=()=>{document.body.dataset.theme=$("#theme").value;if(host)host.preferences(language,$("#theme").value)};
$("#mode").onchange=()=>{modeChanged();send()};for(const id of ["#count","#conversation","#schedule"])$(id).onchange=()=>send();
$("#select-all").onclick=()=>{$$("[data-file]").forEach(e=>e.checked=true);updateFilters();send()};
$("#select-none").onclick=()=>{$$("[data-file]").forEach(e=>e.checked=false);updateFilters();send()};
$$("[aria-label]").forEach(e=>e.dataset.originalLabel=e.getAttribute("aria-label"));setPage("collection",false);
if(typeof QWebChannel==="function"&&typeof qt!=="undefined"){new QWebChannel(qt.webChannelTransport,channel=>{host=channel.objects.talos;host.changed.connect(sync);host.snapshot(sync)})}
else{ text($("#runtime-status"),tr("Unavailable"));$$("[data-action],#mode,#count,#conversation,#schedule,#select-all,#select-none").forEach(e=>e.disabled=true) }

// Suspend nonessential animation while the window is not visible.
document.addEventListener("visibilitychange",()=>document.body.classList.toggle("inactive",document.hidden));
