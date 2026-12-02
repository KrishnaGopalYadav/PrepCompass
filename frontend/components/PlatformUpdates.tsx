"use client";
import { useEffect, useState } from "react";
import { Download, RefreshCw, X } from "lucide-react";
type ReleaseInfo={app_version:string;minimum_supported_version:string;release_channel:string;release_notes_url:string|null};
type InstallPromptEvent=Event&{prompt:()=>Promise<void>;userChoice:Promise<{outcome:"accepted"|"dismissed";platform:string}>};
const CLIENT_VERSION=process.env.NEXT_PUBLIC_APP_VERSION||"0.3.0";
const API_BASE=process.env.NEXT_PUBLIC_API_BASE_URL||"http://localhost:8000";
function compareVersions(left:string,right:string){const a=left.replace(/^v/i,"").split(".").map(v=>Number.parseInt(v,10)||0);const b=right.replace(/^v/i,"").split(".").map(v=>Number.parseInt(v,10)||0);for(let i=0;i<Math.max(a.length,b.length);i++){const d=(a[i]||0)-(b[i]||0);if(d!==0)return d;}return 0;}
export default function PlatformUpdates(){
 const [release,setRelease]=useState<ReleaseInfo|null>(null);const [workerWaiting,setWorkerWaiting]=useState(false);const [installPrompt,setInstallPrompt]=useState<InstallPromptEvent|null>(null);const [dismissed,setDismissed]=useState(false);
 useEffect(()=>{let mounted=true;
  const checkRelease=async()=>{try{const response=await fetch(`${API_BASE}/api/platform/release`,{cache:"no-store",credentials:"include"});if(response.ok){const data=await response.json() as ReleaseInfo;if(mounted)setRelease(data);}}catch{/* best-effort; current app remains usable */}};
  const registerWorker=async()=>{if(process.env.NODE_ENV!=="production"||!("serviceWorker"in navigator))return;try{const registration=await navigator.serviceWorker.register("/sw.js",{scope:"/"});await registration.update();if(mounted)setWorkerWaiting(Boolean(registration.waiting));registration.addEventListener("updatefound",()=>{const installing=registration.installing;installing?.addEventListener("statechange",()=>{if(installing.state==="installed"&&navigator.serviceWorker.controller&&mounted)setWorkerWaiting(true);});});navigator.serviceWorker.addEventListener("controllerchange",()=>{if(mounted)window.location.reload();});}catch{/* restricted context */}};
  const onInstallPrompt=(event:Event)=>{event.preventDefault();setInstallPrompt(event as InstallPromptEvent);};
  checkRelease();registerWorker();window.addEventListener("beforeinstallprompt",onInstallPrompt);const timer=window.setInterval(checkRelease,10*60*1000);
  return()=>{mounted=false;window.clearInterval(timer);window.removeEventListener("beforeinstallprompt",onInstallPrompt);};
 },[]);
 const forced=release?compareVersions(release.minimum_supported_version,CLIENT_VERSION)>0:false;const webUpdate=release?compareVersions(release.app_version,CLIENT_VERSION)>0:false;
 if(dismissed||(!workerWaiting&&!webUpdate&&!forced&&!installPrompt))return null;
 const applyUpdate=()=>{if(workerWaiting&&"serviceWorker"in navigator){navigator.serviceWorker.getRegistration().then(reg=>reg?.waiting?.postMessage({type:"SKIP_WAITING"}));}else window.location.reload();};
 const install=async()=>{if(!installPrompt)return;await installPrompt.prompt();await installPrompt.userChoice;setInstallPrompt(null);};
 return <aside className="pc-platform-update" role="status" aria-live="polite"><div className="pc-platform-update-copy"><strong>{forced?"Update required":workerWaiting||webUpdate?"PrepCompass update available":"Install PrepCompass"}</strong><span>{forced?`Version ${release?.minimum_supported_version} or later is required.`:workerWaiting||webUpdate?`Version ${release?.app_version} is ready. Refresh to use the latest improvements.`:"Add PrepCompass to your device for an app-like experience."}</span></div>{installPrompt&&!forced&&!workerWaiting&&!webUpdate?<button type="button" onClick={install}><Download size={15}/> Install</button>:<button type="button" onClick={applyUpdate}><RefreshCw size={15}/> {forced?"Update now":"Refresh"}</button>}{!forced&&<button className="pc-platform-update-close" type="button" aria-label="Dismiss update notice" onClick={()=>setDismissed(true)}><X size={15}/></button>}{release?.release_notes_url&&<a href={release.release_notes_url} target="_blank" rel="noreferrer">Release notes</a>}</aside>;
}
