// Clicks through the website and checks what it shows. test.py adds this to the page and prints the outcome.
(async () => {
const out=[], ok=(n,c,x="")=>out.push((c?"ok   ":"FAIL ")+n+(c||!x?"":"  got: "+String(x).slice(0,200)));
const MAIN=RESULTS.rows.filter(r=>!r.note), S=RESULTS.setups, fmt=n=>n.toLocaleString("en-US");
const top=(v,c)=>fmt(Math.max(...MAIN.filter(r=>v.includes(S[r.s].v)&&c.includes(S[r.s].c)).map(r=>r.dps))), one=(s,w,a)=>fmt(MAIN.find(r=>r.s===s&&r.w===w&&r.a===a).dps);
const setups=v=>Object.values(S).filter(s=>v.includes(s.v)), now=RESULTS.rows.filter(r=>S[r.s].v!=="v1").length, old=RESULTS.rows.length-now;
const $=s=>document.querySelector(s), P=()=>$("#panels>div:not([hidden])"), T=()=>P().innerText, go=h=>{history.replaceState(null,"",h); dispatchEvent(new HashChangeEvent("hashchange"));};
const pick=(n,v)=>$(`#filters input[name=${n}][value="${v}"]`).click(), sel=(n,v)=>{const s=$(`#filters select[name=${n}]`); s.value=v; s.onchange();}, tab=id=>$("#tab-"+id).click(), rows=()=>P().querySelectorAll(".row").length;
ok("every v3 team is shown",rows()===setups(["v3"]).filter(s=>s.c===1).length,rows()); ok("default best",T().includes(top(["v3"],[1])),T().slice(0,300));
pick("v","live"); ok("every live team is shown",rows()===setups(["live"]).filter(s=>s.c===1).length,rows()); ok("live note",T().includes("Pingmo isn't in the live game"),"");
pick("c","2"); ok("live C2 best",T().includes(top(["live"],[2])),T().slice(0,300)); pick("v","both"); pick("c","both"); ok("both versions and constellations",rows()===setups(["v3","live"]).length,rows());
sel("w","0"); ok("weapon title",T().includes("Each team with Ballad of the Fjords R5"),""); ok("address keeps it",location.hash.includes("w=0"),location.hash);
sel("w","6"); $("#filters input[name=f]").click(); ok("no-5-star filter drops Homa",$("#filters select[name=w]").value==="any" && !T().includes("Homa"),"");
sel("s","1"); ok("set filter",T().includes("Crimson Witch")&&!T().includes("Shimenawa"),""); sel("s","any"); $("#filters input[name=f]").click(); pick("v","v3"); pick("c","1");
P().querySelectorAll(".name button")[1].click(); ok("team link opens Teams",location.hash.startsWith("#hu-tao/teams?")&&location.hash.includes("t=hex"),location.hash); ok("every weapon",rows()===RESULTS.weapons.length,rows());
pick("c","2"); ok("C2 hexslop has support gear",rows()===11&&T().includes("Other support gear"),rows()); P().querySelectorAll("details").forEach(d=>d.open=true);
ok("weapon x set table",P().querySelectorAll("details")[0].querySelectorAll("tbody td").length===36&&P().querySelectorAll("details")[0].innerText.includes(one("hex3c2",7,1)),""); ok("builds has 12 rows",P().querySelectorAll(".build tbody tr").length===12,"");
sel("t","zp"); pick("v","live"); ok("empty state",T().includes("Pingmo isn't in the live game"),T()); P().querySelector(".card button").click(); ok("clear filters",rows()===2*RESULTS.weapons.length,rows());
sel("t","ypl"); pick("v","v3"); pick("c","1"); P().querySelectorAll("details").forEach(d=>d.open=true); ok("a team with one weapon",rows()===2&&T().includes(one("ypl3c1",6,0))&&T().includes("haven't been simulated")&&T().includes("Lan Yan C0"),T().slice(0,300)); pick("c","2"); ok("and nothing for C2",T().includes("Nothing matches"),T()); pick("c","1");
tab("overview"); sel("w","0"); ok("left out for a weapon it doesn't have",!T().includes("Lan Yan"),""); sel("w","any"); ok("listed again",T().includes("Yelan, Pingmo, Lan Yan"),"");
pick("v","both"); sel("s","3"); ok("Marechaussee is only for Furina",rows()===2&&[...P().querySelectorAll(".name button")].every(b=>b.textContent.includes("Furina")),T().slice(0,300)); P().querySelector(".name button").click(); sel("t","zp"); ok("and says so elsewhere",T().includes("only been simulated in the teams with Furina"),T());
sel("t","fyj"); sel("s","any"); pick("v","v3"); P().querySelectorAll("details").forEach(d=>d.open=true); ok("Furina has four sets",rows()===10&&P().querySelectorAll("details")[0].querySelectorAll("tbody td").length===45,rows());
sel("t","ypx"); P().querySelectorAll("details").forEach(d=>d.open=true); ok("Xilonen has three",rows()===11&&P().querySelectorAll("details")[0].querySelectorAll("tbody td").length===36&&!T().includes("Marechaussee"),rows());
tab("compare"); const cs=()=>P().querySelectorAll("select"); ok("compare default",T().includes(one("zp3c1",1,0))&&T().includes(one("hex3c1",1,0)),"");
cs()[0].value="live"; cs()[0].onchange(); ok("switch to live moves the team",cs()[0].value==="live"&&!cs()[2].innerText.includes("Pingmo"),cs()[2].value);
cs()[5].value="v1"; cs()[5].onchange(); ok("v1 in compare",cs()[5].value==="v1"&&cs()[7].value==="hex",cs()[7].value); const h=location.hash; P().querySelector(".filters button").click(); ok("swap",location.hash!==h&&cs()[0].value==="v1",location.hash);
tab("numbers"); pick("v","both"); pick("c","both"); const n=()=>P().querySelectorAll("tbody tr").length; ok("every result is in the table",n()===now,n()); const f=P().querySelector("input[type=search]"); f.value="hexslop homa live"; f.oninput(); ok("search finds both Hexslop teams",n()===12,n());
ok("unused columns hidden",!T().includes("Xingqiu"),""); ok("table fits",P().querySelector(".scroll").scrollWidth<=P().querySelector(".scroll").clientWidth,P().querySelector(".scroll").scrollWidth);
f.value=""; f.oninput(); const first=()=>P().querySelector("tbody tr").innerText; ok("highest first",first().includes(top(["v3","live"],[1,2])),first()); P().querySelectorAll("th button")[5].click(); ok("sorting flips",!first().includes(top(["v3","live"],[1,2])),first());
let blob; const cu=URL.createObjectURL, cl=HTMLAnchorElement.prototype.click; URL.createObjectURL=b=>{blob=b;return "#";}; HTMLAnchorElement.prototype.click=()=>{}; [...P().querySelectorAll("button")].find(b=>b.textContent==="Download CSV").click(); URL.createObjectURL=cu; HTMLAnchorElement.prototype.click=cl; ok("CSV is made",blob&&blob.size>30000,blob&&blob.size);
tab("old"); ok("v1/v2 tab",P().querySelectorAll("section").length===setups(["v1"]).length&&rows()===old,rows()); ok("v1/v2 hides the filters",$("#filters").hidden,"");
tab("about"); ok("about",T().includes("Staff of Homa counts"),"");
go("#xiao"); ok("Xiao in development",$("#soon").innerText.includes("Xiao")&&$("#soon").innerText.includes("In development")&&$("#bar").hidden&&$("#panels").hidden,""); go("#varka"); ok("unknown character opens Hu Tao",$("#soon").hidden&&!$("#panels").hidden,"");
go("#hu-tao/teams?t=yxs&v=live&c=2&s=2"); ok("link opens the same view",T().includes("Yelan, Xingqiu, Sucrose")||T().includes("Gilded")&&rows()===9,rows());
let sent; const op=window.open; window.open=u=>{sent=new URL(u);}; const form=$("#request"), send=text=>{sent=null; $("#wish").value=text; form.requestSubmit(); return sent&&sent.searchParams;};
ok("an empty request isn't sent",!send(""),sent); let r=send("Hu Tao & Furina #1\nC1"); ok("request opens a filled-in issue",sent.pathname==="/LtBaguette/Genshin-Simulator/issues/new"&&r.get("template")==="request.yml"&&r.get("what")==="Hu Tao & Furina #1\nC1"&&r.get("title")==="Request: Hu Tao & Furina #1",sent);
form.elements.kind.value="problem"; r=send("Wrong number"); ok("problem keeps the view",r.get("template")==="website-problem.yml"&&r.get("view").includes("t=yxs"),sent); window.open=op;
const th=document.documentElement.dataset.theme; $("#theme").click(); ok("theme switches",document.documentElement.dataset.theme!==th,"");
// Your own artifacts. GSIM comes from test.py: the simulator's lists, and what Python gives for the same fights.
const same=(a,b)=>JSON.stringify([...a].sort())===JSON.stringify([...b].sort()), until=async(f,s=60)=>{for(const end=Date.now()+1000*s;!f()&&Date.now()<end;) await new Promise(r=>setTimeout(r,20)); return f();};
go("#hu-tao/own?o="+GSIM.tried); const box=t=>[...P().querySelectorAll("label")].find(l=>l.firstChild.textContent===t).lastChild, press=t=>[...P().querySelectorAll("button")].find(b=>b.textContent===t).click(), shown=()=>P().querySelector(".total")?.textContent, said=()=>P().querySelector("[role=status]").textContent, type=(t,v)=>{box(t).value=v; box(t).oninput();};
for(const piece of ["Sands","Goblet","Circlet"]) ok("main stats for "+piece,same([...box(piece).options].map(o=>o.value),GSIM.mains[piece]),[...box(piece).options].map(o=>o.value));
const tried=MAIN.find(r=>`${r.s}.${r.w}.${r.a}`===GSIM.tried), rolls=n=>2+parseInt(tried.r.split(", ").find(x=>x.endsWith(" "+n))||0), names={...Object.fromEntries(Object.keys(GSIM.rolls).map(n=>[n,n])),"HP%":"HP %","ATK%":"ATK %","DEF%":"DEF %",ER:"ER %","CRIT Rate":"CRIT Rate %","CRIT DMG":"CRIT DMG %"};
ok("starts with the KQMS build",Object.entries(GSIM.rolls).every(([n,v])=>Math.abs(+box(names[n]).value-v*rolls(n))<.006)&&["Sands","Goblet","Circlet"].map(x=>box(x).value).join(" / ")===tried.m,"");
const isError=()=>P().querySelector(".bad"); for(const bad of ["-5","abc","1e3"]) { type("EM",bad); press("Simulate"); ok("refuses EM "+bad,isError()&&said().startsWith("EM: write a number"),said()); }
type("EM","50"); box("Constellation").value="2"; box("Constellation").onchange(); ok("your numbers stay when the setup changes",box("EM").value==="50"&&location.hash.includes("o=yxs3c2"),box("EM").value); go("#hu-tao/own?o="+GSIM.tried);
press("Use the KQMS build"); ok("the KQMS build comes back",box("EM").value!=="50",box("EM").value);
const slide=n=>{const s=P().querySelector("input[type=range]"); s.value=n; s.oninput();}, worth=()=>P().querySelector(".slider b").textContent, useful=["CRIT Rate","CRIT DMG","HP%","EM"], count=list=>list.reduce((n,x)=>n+box(names[x]).value/GSIM.rolls[x],0), near=(a,b)=>Math.abs(a-b)<.02;
const start=Object.keys(names).map(x=>box(names[x]).value).join(); ok("the slider starts at KQMS",worth()==="28 (KQMS)"&&near(count(useful),28),worth());
ok("every step has 40 rolls",[15,20,27,29,35,38].every(n=>{slide(n); return near(count(useful),n)&&near(count(Object.keys(names)),40)&&worth()===String(n);}),worth()); slide(28); ok("28 is the KQMS build again",Object.keys(names).map(x=>box(names[x]).value).join()===start,"");
slide(35); type("EM",+box("EM").value+GSIM.rolls.EM*1.5); ok("typing moves the slider",worth()==="36.5",worth()); type("EM","abc"); ok("no count for a wrong number",worth()==="–",worth());
slide(35); box("Constellation").value="2"; box("Constellation").onchange(); ok("the slider stays when the setup changes",worth()==="35"&&near(count(useful),35),worth()); go("#hu-tao/own?o="+GSIM.tried); press("Use the KQMS build"); ok("the button resets the slider",worth()==="28 (KQMS)",worth());
go("#hu-tao/own?o=fyj3c1.6.3"); ok("Marechaussee can be chosen for Furina",box("Artifact set").options.length===4&&box("Artifact set").selectedOptions[0].text==="Marechaussee Hunter",box("Artifact set").value);
if (GSIM.online) { press("Simulate"); await until(()=>P().querySelector("progress").value>=2||isError()); ok("and Furina's team simulated",shown()&&!isError(),said()); press("Stop"); }
go("#hu-tao/own?o=ypl3c1.6.0"); ok("the team with one weapon can be chosen",box("Team").value==="ypl"&&box("Weapon").options.length===1&&box("Artifact set").options.length===2,box("Team").value);
if (GSIM.online) { slide(28); press("Simulate"); await until(()=>P().querySelector("progress").value>=2||isError()); ok("and simulated",shown()&&!isError(),said()); press("Stop"); }
go("#hu-tao/own?o="+GSIM.tried); press("Use the KQMS build");
if (GSIM.online) {
  press("Simulate"); ok("can be stopped",!P().querySelector("button.main:not([hidden])"),""); await until(()=>P().querySelector("progress").value>=3||isError()); press("Stop"); const n=P().querySelector("progress").value;
  ok("the browser gives the same DPS as Python",shown()===fmt(Math.round(GSIM.expected[n-1]))&&said().includes(`${n} fights`),`${shown()} after ${n}, Python ${fmt(Math.round(GSIM.expected[n-1]||0))}. ${said()}`);
  const text=T(); await new Promise(r=>setTimeout(r,1500)); ok("nothing runs after Stop",T()===text,said());
  type("CRIT Rate %","200"); ok("a change clears the result",!shown(),shown()); press("Simulate"); await until(isError); ok("impossible stats get a clear message",said().includes("too high: substats can give at most"),said());
  const dps=[]; for(const n of [15,28,38]) { slide(n); press("Simulate"); await until(()=>shown()||isError()); dps.push(isError()?0:+shown().replace(/,/g,"")); press("Stop"); } ok("more rolls give more DPS",dps[0]>0&&dps[0]<dps[1]&&dps[1]<dps[2],dps);
  type("CRIT Rate %","40,5"); press("Simulate"); await until(()=>shown()||isError()); ok("a comma works too",shown()&&!isError(),said()); press("Stop");
}
fetch("/outcome",{method:"POST",body:out.join("\n")});
})();
