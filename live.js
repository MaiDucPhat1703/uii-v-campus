// Live public summary: booking contacts and inquiry details are never deployed.
let live = null;
const baseData = data, baseDetails = details, baseRender = render;
const liveNotice = $('notice');
const toolbar = document.createElement('div');
toolbar.className='filters'; toolbar.style.marginTop='12px';
toolbar.innerHTML='<button id="refreshLive">Cập nhật dữ liệu</button><span id="syncStatus" class="muted">Đang kiểm tra dữ liệu nguồn…</span>';
liveNotice.after(toolbar);
const detailPanel=$('detail').parentNode;
const calendarControls=document.createElement('div');calendarControls.className='filters';calendarControls.style.margin='15px 0';
calendarControls.innerHTML='<label>Chọn ngày (tuần tương ứng)<input id="weekDate" type="date"></label><button id="prevWeek">Tuần trước</button><button id="nextWeek">Tuần sau</button>';
$('detail').before(calendarControls);
const rankingPanel=document.createElement('section');rankingPanel.className='panel';rankingPanel.innerHTML='<h2>Xếp hạng người sử dụng</h2><p>Danh tính được ẩn trong bản công khai. Nhập HTML lịch nguồn trên máy để xem tên người đặt thật.</p><div id="liveRanking" class="scroll"></div>';
detailPanel.after(rankingPanel);
function chosenDate(){return $('year').value==='2026'?'2026-12-03':'2025-12-31'}
function setWeek(){ $('weekDate').value=chosenDate(); }
setWeek();
const iso=d=>d.toISOString().slice(0,10);
function moveWeek(n){const d=new Date(($('weekDate').value||chosenDate())+'T00:00:00Z');d.setUTCDate(d.getUTCDate()+n*7);if(d.getUTCFullYear()===+$('year').value){$('weekDate').value=iso(d);details()}}
$('prevWeek').onclick=()=>moveWeek(-1);$('nextWeek').onclick=()=>moveWeek(1);$('weekDate').onchange=()=>details();
data=function(y,r){return importedYears.has(y)?baseData(y,r):live?.summary?.[y]?.[r]||baseData(y,r)};
details=function(){
 const y=$('year').value,r=$('room').value;
 if(importedYears.has(y)){baseDetails();$('liveRanking').innerHTML='<p>Đang xem phân tích chi tiết từ file nội bộ.</p>';return}
 if(!live?.slots){baseDetails();return}
 const date=new Date(($('weekDate').value||chosenDate())+'T00:00:00Z');date.setUTCDate(date.getUTCDate()-(date.getUTCDay()+6)%7);
 const dates=Array.from({length:7},(_,i)=>iso(new Date(+date+i*86400000)));
 const filtered=live.slots.filter(x=>x[0].startsWith(y)&&(r==='all'||x[1]===r));
 const q=$('search').value.trim().toLowerCase();
 const rows=filtered.filter(x=>dates.includes(x[0])&&x.join(' ').toLowerCase().includes(q));
 $('recordinfo').textContent=`${dates[0]} – ${dates[6]} · ${rows.length} lượt đặt`; 
 $('detail').innerHTML='<div class="weekgrid">'+dates.map((d,i)=>`<div class="day"><strong>${['Thứ Hai','Thứ Ba','Thứ Tư','Thứ Năm','Thứ Sáu','Thứ Bảy','Chủ Nhật'][i]}</strong><small>${d.split('-').reverse().join('/')}</small>${rows.filter(x=>x[0]===d).sort((a,b)=>a[2].localeCompare(b[2])).map(x=>`<div class="slot"><b>${safe(x[1])}</b><br>${safe(x[2])} – ${safe(x[3])}</div>`).join('')||'<p>Không có lịch</p>'}</div>`).join('')+'</div>';
 const rankings=live.rankings?.[y]||{};let totals=new Map();for(const room of (r==='all'?keys:[r]))for(const [name,count,hrs] of (rankings[room]||[])){const v=totals.get(name)||[0,0];v[0]+=count;v[1]+=hrs;totals.set(name,v)}
 $('liveRanking').innerHTML='<table><thead><tr><th>Người đặt</th><th>Số lượt</th><th>Tổng giờ</th><th>TB giờ/lượt</th></tr></thead><tbody>'+[...totals].sort((a,b)=>b[1][0]-a[1][0]||b[1][1]-a[1][1]).filter(([name])=>name.toLowerCase().includes(q)).slice(0,20).map(([name,v])=>`<tr><td>${safe(name)}</td><td>${v[0]}</td><td>${fmt(v[1])}</td><td>${fmt(v[1]/v[0])}</td></tr>`).join('')+'</tbody></table>';
};
render=function(){baseRender();if(live&&!importedYears.has($('year').value)&&$('year').value==='2026')$('coverage').textContent=`01/01/2026 – ${live.through.split('-').reverse().join('/')} · 12 tháng lịch (tháng hiện tại có thể chưa kết thúc)`;details()};
$('year').onchange=()=>{setWeek();render()};$('room').onchange=render;$('search').oninput=details;
const style=document.createElement('style');style.textContent='.weekgrid{display:grid;grid-template-columns:repeat(7,minmax(135px,1fr));gap:9px;min-width:965px}.day{padding:12px;background:#f4f8f9;border:1px solid #dae7eb;border-radius:9px;min-height:145px}.day small{display:block;color:#6b7d86}.slot{padding:8px;margin-top:8px;background:#e1f4f0;border-left:3px solid #089c9e;border-radius:5px;font-size:14px}.day p{font-size:13px}';document.head.append(style);
async function refreshLive(){try{$('syncStatus').textContent='Đang kiểm tra…';const res=await fetch('./data.json?ts='+Date.now(),{cache:'no-store'});if(!res.ok)throw Error('Chưa có bản đồng bộ');const payload=await res.json();if(!payload.summary||!payload.slots||!payload.updated)throw Error('Dữ liệu chưa hợp lệ');live=payload;$('syncStatus').textContent='Đồng bộ gần nhất: '+new Date(payload.updated).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh'})+' (GMT+7)';if(!importedYears.size)liveNotice.textContent='Dữ liệu được tổng hợp trực tiếp từ UII Schedule. Lịch tự kiểm tra bản dữ liệu mới mỗi 60 giây; nguồn được đồng bộ định kỳ.';render()}catch(e){$('syncStatus').textContent='Chưa tải được dữ liệu tự động; đang dùng bản chụp đã kiểm chứng.'}}
$('refreshLive').onclick=refreshLive;refreshLive();setInterval(refreshLive,60000);
