const $ = s => document.querySelector(s);
const clips = [
  {id:'light',title:'白昼断层',start:6.02,end:11.22,speed:.6},
  {id:'window',title:'一拍一扇窗',start:4,end:11.8,speed:1},
  {id:'ink',title:'漫画片头',start:1.7,end:11.9,speed:1},
];
const bg=$('#bg'), still=$('#still'), viewer=$('#viewer'), player=$('#player'), freeze=$('#freeze');
const cards=[...document.querySelectorAll('.film')];
let active=0, paused=matchMedia('(prefers-reduced-motion:reduce)').matches||Boolean(navigator.connection?.saveData), visible=true;
function repaint(){
  freeze.querySelector('use').setAttribute('href',paused?'#play':'#pause');
  freeze.setAttribute('aria-label',paused?'播放背景视频':'暂停背景视频');
  $('.meter').classList.toggle('paused',paused);
  if(paused || viewer.open || !visible || document.hidden){bg.pause();return}
  if(!bg.getAttribute('src')) {load();return}
  bg.play().catch(e=>{if(e.name!=='AbortError'){paused=true;repaint()}});
}
function load(){
  const clip=clips[active];
  bg.onloadedmetadata=()=>{bg.currentTime=clip.start;bg.playbackRate=clip.speed};
  bg.onseeked=()=>{bg.classList.add('loaded')};
  bg.src='media/'+clip.id+'.mp4';
  bg.muted=true;repaint();
}
function select(index){
  active=(index+clips.length)%clips.length;
  const clip=clips[active];
  $('#activeTitle').textContent=clip.title;
  $('#show').setAttribute('aria-label','播放 '+clip.title+' 完整片段');
  cards.forEach((card,i)=>card.classList.toggle('current',active===i));
  bg.classList.remove('loaded');
  bg.pause(); bg.removeAttribute('src'); bg.load();
  still.src='media/'+clip.id+'.jpg';
  repaint();
}
bg.ontimeupdate=()=>{if(!bg.seeking&&bg.currentTime>=clips[active].end) bg.currentTime=clips[active].start};
bg.onended=()=>{bg.currentTime=clips[active].start;repaint()};
$('#prev').onclick=()=>select(active-1);
$('#next').onclick=()=>select(active+1);
freeze.onclick=()=>{paused=!paused;repaint()};
document.addEventListener('visibilitychange',repaint);
new IntersectionObserver(([e])=>{visible=e.isIntersecting;repaint()}).observe($('.hero'));
function movie(id){
  const index=clips.findIndex(x=>x.id===id);
  const demo=id==='demo';
  $('#movieTitle').textContent=demo?'怎么用 ClipWish':clips[index].title;
  $('#explain').textContent=demo?'只发提示词就用 Hit Me。先看方案，确认后再拍。':cards[index].querySelector('small').textContent;
  const file = demo ? 'walkthrough' : id;
  player.poster='media/'+file+'.jpg';player.src='media/'+file+'.mp4';
  viewer.showModal();bg.pause();
  if(!demo&&index!==active)select(index);
  player.play().catch(()=>{});
}
viewer.addEventListener('close',()=>{player.pause();player.removeAttribute('src');player.load();repaint()});
viewer.onclick=e=>{
  if(e.target!==viewer)return;
  const r=viewer.getBoundingClientRect();
  if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)viewer.close();
};
$('#close').onclick=()=>viewer.close();
$('#show').onclick=()=>movie(clips[active].id);
document.querySelectorAll('[data-movie]').forEach(b=>b.onclick=()=>movie(b.dataset.movie));
const promptText=$('#prompt').textContent.trim(), toast=$('.toast');
let reset, dismiss;
function feedback(message){
  clearTimeout(dismiss);(viewer.open?viewer:document.body).append(toast);
  toast.textContent=message;toast.classList.add('seen');
  dismiss=setTimeout(()=>toast.classList.remove('seen'),3700);
}
async function copy(event){
  const surprise = event.currentTarget.id === 'hitMe';
  let ok=false;
  try{await navigator.clipboard.writeText(promptText);ok=true}
  catch{
    const t=document.createElement('textarea');t.value=promptText;t.style='position:fixed;left:-9000px;top:0';
    (viewer.open?viewer:document.body).append(t);t.select();
    try{ok=document.execCommand('copy')}catch{}t.remove();
  }
  if(!ok){
    if(viewer.open)viewer.close();
    $('#how').scrollIntoView();const r=document.createRange();r.selectNodeContents($('#prompt'));
    const s=window.getSelection();s.removeAllRanges();s.addRange(r);
    feedback('已选中提示词，请手动复制。');return;
  }
  const label=copied=>document.querySelectorAll('.duplicate').forEach(b=>{
    b.querySelector('span').textContent=copied?'已复制':'复制提示词';
    b.querySelector('use').setAttribute('href',copied?'#check':'#copy');
  });
  clearTimeout(reset);label(true);reset=setTimeout(()=>label(false),3600);
  feedback(surprise?'Hit Me 已复制。发给 Codex 先看方案，你确认后才开拍。':'已复制。到 Codex 粘贴，可附视频、图片或一句话。');
}
document.querySelectorAll('.duplicate, #hitMe').forEach(b=>b.onclick=copy);
select(0);
const watchId=new URLSearchParams(location.search).get('watch');
if(watchId==='demo'||clips.some(item=>item.id===watchId))movie(watchId);
