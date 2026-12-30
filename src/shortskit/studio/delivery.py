"""Self-contained review packages. No server, CDN or project assets required."""

import hashlib
import json
import shutil
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from threading import Event

from .. import ShortsError
from ..captions import dump
from ..media import run
from ..project import Project
from ..render import dimensions, render
from .model import Edit


def _stills(project: Project, folder: Path, cancel: Event | None) -> None:
    cuts = project.cuts()
    count = len(cuts) - 1
    # Include both bookends even when there are hundreds of cuts.
    indices = [round(i * (count - 1) / 11) for i in range(12)] if count > 12 else range(count)
    frames = [(cuts[i] + cuts[i + 1]) // 2 for i in indices]
    common = ["-nostdin", "-n", "-i", "video.mp4"]
    output = ["-frames:v", "1", "-q:v", "2", "-update", "1"]
    run(
        "ffmpeg",
        [*common, "-vf", f"select=eq(n\\,{frames[0]})", *output, "cover.jpg"],
        folder,
        timeout=max(90, project.duration // 20),
        cancel=cancel,
    )
    select = "+".join(f"eq(n\\,{frame})" for frame in frames)
    columns = min(4, len(frames))
    rows = (len(frames) + columns - 1) // columns
    layout = f"tile={columns}x{rows}:nb_frames={len(frames)}:padding=4:color=0x141621"
    run(
        "ffmpeg",
        [*common, "-vf", f"select={select},scale=270:480,{layout}", *output, "scenes.jpg"],
        folder,
        timeout=max(90, project.duration // 20),
        cancel=cancel,
    )
    for name in ("cover.jpg", "scenes.jpg"):
        image = folder / name
        if not image.is_file() or not image.stat().st_size:
            raise ShortsError(f"FFmpeg did not produce {name}")


def _check(cancel: Event | None) -> None:
    if cancel is not None and cancel.is_set():
        raise ShortsError("Delivery cancelled")


def _checksums(folder: Path, cancel: Event | None) -> None:
    lines = []
    for path in sorted(folder.rglob("*")):
        if not path.is_file():
            continue
        digest = hashlib.sha256()
        with path.open("rb") as source:
            while data := source.read(1024 * 1024):
                _check(cancel)
                digest.update(data)
        lines.append(f"{digest.hexdigest()}  {path.relative_to(folder).as_posix()}\n")
    (folder / "SHA256SUMS").write_text("".join(lines), encoding="ascii", newline="\n")


def deliver(
    versions: list[tuple[str, Edit]],
    destination: Path,
    *,
    width: int = 1080,
    clean: bool = False,
    progress: Callable[[str], None] | None = None,
    cancel: Event | None = None,
) -> Path:
    """Render each named cut to a numbered folder and return the new review directory."""
    dimensions(width)
    if not versions:
        raise ShortsError("Choose at least one version for delivery")
    _check(cancel)
    projects = []
    for name, edit in versions:
        if not isinstance(name, str) or not name.strip():
            raise ShortsError("Give every version a name")
        projects.append((name.strip(), edit.compile()))
    try:
        destination.mkdir(parents=True)
    except FileExistsError as exc:
        raise ShortsError(f"{destination} already exists. Choose a new folder.") from exc

    def report(message: str):
        if progress:
            progress(message)
        _check(cancel)

    try:
        entries = []
        for i, (name, project) in enumerate(projects, 1):
            label = f"{i}/{len(projects)} · {name}"
            folder = destination / f"{i:02d}"
            folder.mkdir()
            report(f"{label} · Rendering video")
            render(project, folder / "video.mp4", width=width, cancel=cancel)
            if clean:
                report(f"{label} · Preparing clean master")
                if project.tokens or project.video.progress:
                    render(
                        replace(
                            project, tokens=[], video=replace(project.video, progress=False)
                        ),
                        folder / "clean.mp4",
                        width=width,
                        cancel=cancel,
                    )
                else:
                    shutil.copyfile(folder / "video.mp4", folder / "clean.mp4")
            report(f"{label} · Building contact sheet")
            _stills(project, folder, cancel)
            words = []
            if project.tokens:
                for ext in (".srt", ".vtt", ".json"):
                    data = dump(project.tokens, ext)
                    (folder / ("words" + ext)).write_text(data, encoding="utf8")
                    if ext == ".json":
                        words = json.loads(data)
            entries.append(
                {
                    "name": name,
                    "dir": folder.name,
                    "words": words,
                    "clean": clean,
                    "seconds": project.duration / 1000,
                    "scenes": len(project.shots),
                }
            )
        report("Building offline review and SHA-256 checksums")
        # Keep arbitrary captions and labels out of HTML syntax, even </script>.
        payload = json.dumps(entries, ensure_ascii=True).replace("<", r"\u003c")
        (destination / "index.html").write_text(
            _PAGE.replace("__DATA__", payload), encoding="utf8"
        )
        _checksums(destination, cancel)
        _check(cancel)
    except BaseException as exc:
        shutil.rmtree(destination)
        if isinstance(exc, ShortsError):
            _check(cancel)
        raise
    return destination


_PAGE = r"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; media-src 'self' file:; img-src 'self' file:; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>ShortsKit · Cut review</title>
<style>
*{box-sizing:border-box}body{margin:auto;max-width:1060px;padding:3vw;color:#eceef7;
background:radial-gradient(ellipse at top left,#23253a,transparent 65%),#101118;font:16px/1.55 system-ui}
header,nav{display:flex;align-items:center;flex-wrap:wrap;gap:12px}header{justify-content:space-between}
strong{letter-spacing:.14em}b,a{color:#8cf4cb}small,p{color:#b8bdda}main{display:grid;
grid-template-columns:minmax(240px,41%) 1fr;gap:4vw;margin:24px 0}
video{width:100%;aspect-ratio:9/16;background:#050606;border-radius:18px;max-height:76vh}
section{min-width:0}h1{line-height:1.2;overflow-wrap:anywhere;margin:.4em 0}
button,input,select{font:inherit;color:inherit;border-radius:10px;background:#232635;
border:1px solid #44485e;padding:.5em .8em;max-width:100%}select{color-scheme:dark}
button{cursor:pointer;border:none;background:none;padding:.25em .35em;overflow-wrap:anywhere}
button:hover{background:#353951}button[aria-current=true]{background:#8cf4cb;color:#111}
input{width:100%;margin:12px 0 10px}#words{max-height:22vh;overflow:auto}
input[type=checkbox]{width:auto;accent-color:#8cf4cb}
#match{color:#8cf4cb;display:block}form{display:flex;gap:6px;align-items:center}
form button,#download{background:#8cf4cb;color:#111;white-space:nowrap;font-weight:600;padding:.45em .6em}
#notes{max-height:18vh;overflow:auto}#notes button{text-align:left;font-size:.9rem}
#notes div{display:flex;justify-content:space-between;border-bottom:1px solid #383b51}
#notes button+button{color:#ffb2ab}details{margin-top:18px}summary{cursor:pointer}
#download{font-size:.85rem;margin-top:12px}#download:disabled{opacity:.55;cursor:default}
nav{border-top:1px solid #383b51;margin-top:24px;padding-top:15px;font-size:.9em}
@media(max-width:650px){main{display:block}video{max-height:48vh}section{margin-top:18px}}
</style>
<header><strong><b>◩</b> SHORTSKIT</strong><select aria-label="Cut version" id="cuts"></select></header>
<main><video id="player" controls playsinline preload="metadata"></video>
<section><small id="number"></small><h1 id="title"></h1><p id="stats"></p>
<label id="switch"><input type="checkbox" id="follow" checked> Follow the current word across cuts</label>
<small role="status" id="match"></small>
<input id="search" type="search" aria-label="Filter transcript" placeholder="Search words · click one to seek">
<div id="words"></div>
<details open><summary>Time-stamped feedback</summary>
<form id="feedback"><input id="note" placeholder="Pause and add a note" aria-label="Feedback" maxlength="1000" required><button>Add note</button></form>
<div id="notes"></div><button id="download" disabled>Save notes (.txt)</button>
<small> Save before closing this tab.</small></details>
<nav id="files" aria-label="Files"></nav></section></main>
<script>
const versions=__DATA__;
const el=id=>document.getElementById(id), player=el('player'), cuts=el('cuts'), search=el('search');
let current, active, buttons;
const notes=[];
el('switch').hidden=versions.length===1;
el('note').onfocus=()=>player.pause();
function drawNotes(){
  const list=el('notes');list.replaceChildren();
  notes.forEach((n,i)=>{
    const row=document.createElement('div'), jump=document.createElement('button'), del=document.createElement('button');
    jump.textContent=versions[n.cut].name+' · '+n.time.toFixed(3)+'s — '+n.text;
    jump.onclick=()=>{cuts.selectedIndex=n.cut;show(n.time)};
    del.textContent='Remove';del.onclick=()=>{notes.splice(i,1);drawNotes()};
    row.append(jump,del);list.append(row);
  });
  el('download').disabled=!notes.length;
}
el('feedback').onsubmit=event=>{
  event.preventDefault();
  const text=el('note').value.trim();if(!text)return;
  notes.push({cut:cuts.selectedIndex,time:player.currentTime,text});
  el('note').value='';drawNotes();
};
el('download').onclick=()=>{
  const lines=notes.map(n=>versions[n.cut].name+' | '+n.time.toFixed(3)+'s | '+n.text);
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([lines.join('\n')+'\n'],{type:'text/plain;charset=utf-8'}));
  a.download='ShortsKit-notes.txt';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
};
function corresponding(source,t,dest){
  const i=source.findIndex(w=>w.start<=t && t<w.end);
  if(i<0)return null;
  const key=w=>w.text.normalize('NFC').toLowerCase();
  const needle=key(source[i]);
  let best=-1,score=-1,ties=0;
  dest.forEach((w,j)=>{
    if(key(w)!==needle)return;
    let rank=0;
    for(const d of [-3,-2,-1,1,2,3]){
      if(source[i+d] && dest[j+d] && key(source[i+d])===key(dest[j+d]))rank+=4-Math.abs(d);
    }
    if(rank>score){best=j;score=rank;ties=1}
    else if(rank===score)ties++;
  });
  if(best<0 || ties>1)return null;
  const w=dest[best],old=source[i];
  return {text:w.text, time:w.start+(t-old.start)/(old.end-old.start)*(w.end-w.start)};
}
versions.forEach((v,i)=>cuts.add(new Option((i+1)+' / '+v.name,i)));
function highlight(){
  const t=player.currentTime, w=current.words;
  let lo=0, hi=w.length;
  while(lo<hi){const mid=(lo+hi)>>1;if(w[mid].end<=t)lo=mid+1;else hi=mid}
  const next=w[lo]?.start<=t?buttons[lo]:null;
  if(next===active)return;
  active?.removeAttribute('aria-current');
  active=next;
  active?.setAttribute('aria-current','true');
}
function filter(){
  const q=search.value.trim().toLowerCase();
  buttons.forEach(b=>b.hidden=!b.textContent.toLowerCase().includes(q));
  el('noMatch').hidden=buttons.some(b=>!b.hidden);
}
function show(at){
  const i=cuts.selectedIndex;
  const follow=current && at===undefined && el('follow').checked;
  const anchor=follow?corresponding(current.words,player.currentTime,versions[i].words):null;
  el('match').textContent=anchor?'Matched “'+anchor.text+'”':follow?'No unique word match · starting at the beginning':'';
  const start=at ?? anchor?.time ?? 0;
  current=versions[i];
  const v=current, delta=v.seconds-versions[0].seconds;
  player.pause();
  player.onloadedmetadata=()=>{player.currentTime=start;highlight()};
  player.poster=v.dir+'/cover.jpg';player.src=v.dir+'/video.mp4';
  el('number').textContent='CUT '+(i+1)+' / '+versions.length;
  el('title').textContent=v.name;
  el('stats').textContent=v.seconds.toFixed(3)+' s · '+v.scenes+' scenes · '+v.words.length+' words'
    +(i?' · '+(delta>0?'+':'')+delta.toFixed(3)+' s vs first cut':'');
  const list=el('words'), files=el('files');
  list.replaceChildren();files.replaceChildren();search.value='';search.hidden=!v.words.length;
  buttons=v.words.map(w=>{
    const b=document.createElement('button');
    b.textContent=w.text;b.title=w.start+' – '+w.end+' s';
    if(w.emphasis)b.style.fontWeight='bold';
    b.onclick=()=>{player.currentTime=w.start;highlight()};
    list.append(b);return b;
  });
  const empty=document.createElement('p');empty.id='noMatch';
  empty.textContent=v.words.length?'No matching words':'No captions on this cut';list.append(empty);
  function link(url,label){
    const a=document.createElement('a');a.href=v.dir+'/'+url;a.textContent=label;files.append(a);
  }
  link('video.mp4','MP4');if(v.clean)link('clean.mp4','Clean master');
  link('cover.jpg','Cover');link('scenes.jpg','Contact sheet');
  if(v.words.length)for(const ext of ['srt','vtt','json'])link('words.'+ext,ext.toUpperCase());
  filter();list.scrollTop=0;highlight();
}
player.ontimeupdate=highlight;cuts.onchange=()=>show();search.oninput=filter;show();
</script></html>
"""
