// Perspective camera in world coordinates. The same scene survives selection and worker updates.
const circuit=(()=>{
 const pal=['#164ed5','#00857c','#df641a','#7743c1'];
 const sites=[[-231,-201],[231,-201],[-231,201],[231,201],[0,0]];
 const wide=[0,0,0,.555,1,0];
 const mix=(a,b,t)=>a+(b-a)*t;
 function mount(root){
  const canvas=root.querySelector('canvas'), ctx=canvas.getContext('2d');
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  const markers=[...root.querySelectorAll('.marker')];
  let width,height,scale,pose=wide,start=wide,end=wide,began=0,duration=0,arc=0;
  let focus=-1,selected=0,hover=-1,old=0,hits=[],clock=0,phase=0,ready=false;
  function resize(){
   width=root.clientWidth;height=root.clientHeight;
   const dpr=Math.min(2,devicePixelRatio);
   canvas.width=width*dpr;canvas.height=height*dpr;ctx.setTransform(dpr,0,0,dpr,0,0);
   ctx.lineJoin='round';ctx.lineCap='round';old=-1000;
  }
  const ro=new ResizeObserver(resize);ro.observe(root);resize();
  function update(i,j,s){
   selected=i;phase=s;old=-1000;
   if(focus===j)return;
   const cross=focus>=0&&j>=0&&pose[5]>.24;
   focus=j;start=pose;began=performance.now();
   end=j<0?wide:[...sites[j],(j%2?.26:-.25),.337,2.58,1];
   arc=cross?.56:.095;duration=reduced.matches?0:cross?1780:1320;
   ready=false;
   if(j>=0)root.classList.add('focused');root.classList.remove('settled');
  }
  const hit=e=>{
   const r=canvas.getBoundingClientRect(),x=e.clientX-r.left,y=e.clientY-r.top;
   return hits.findIndex(([a,b,r,h])=>Math.abs(x-a)<r&&Math.abs(y-b)<h);
  };
  canvas.onpointermove=e=>{hover=hit(e);canvas.style.cursor=hover<0?(focus>=0?'zoom-out':'default'):'pointer'};
  canvas.onpointerleave=()=>hover=-1;
  canvas.onclick=e=>{
   const i=hit(e);
   if(i===4&&focus<0)actions.hub();
   else if(i>=0&&i<4){pause();moveSel(i)}
   else if(focus>=0)actions.fit();
  };
  function path(points,fill,stroke,lw=1,closed=true){
   ctx.beginPath();ctx.moveTo(...points[0]);for(let k=1;k<points.length;k++)ctx.lineTo(...points[k]);
   if(closed)ctx.closePath();
   if(fill){ctx.fillStyle=fill;ctx.fill()}
   if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=lw;ctx.stroke()}
  }
  const line=(a,c,w)=>path(a,null,c,w,false);
  function circle([x,y],r,color){ctx.fillStyle=color;ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);ctx.fill()}
  function grad(a,b,...colors){
   const g=ctx.createLinearGradient(...a,...b);colors.forEach((c,i)=>g.addColorStop(i/(colors.length-1),c));return g
  }
  function frame(now){
   if(!root.isConnected){ro.disconnect();return}
   requestAnimationFrame(frame);
   const t=duration?Math.min(1,(now-began)/duration):1;
   if(!width||!height||now-old<(t<1?12:reduced.matches?1e5:31))return;
   old=now;clock=reduced.matches?0:now*.001;
   const u=t*t*t*(10+t*(6*t-15)),swing=Math.sin(Math.PI*u);
   pose=start.map((a,i)=>mix(a,end[i],u));
   pose[2]+=.16*swing*(focus%2?1:-1);pose[3]+=.19*swing;
   pose[4]*=1-arc*swing;
   if(arc>.4)pose[5]*=1-.97*swing;
   // Fade distant equipment by distance from the moving camera target.
   const visibility=i=>1-Math.min(1,Math.hypot(sites[i][0]-pose[0],sites[i][1]-pose[1])/170)*Math.max(0,(pose[5]-.45)/.55);
   if(!ready&&u>.93){ready=true;root.classList.toggle('settled',focus>=0);root.classList.toggle('focused',focus>=0)}
   const [tx,tz,yaw,pitch,mag,close]=pose;
   const small=width<540;
   scale=Math.min(width/930,(height-(small?85:72))/400)*mag;
   const cos=Math.cos(yaw),sin=Math.sin(yaw),up=Math.sin(pitch),forward=Math.cos(pitch);
   const cx=width*(.5-close*(small?.205:.194)),cy=height*.50+scale*43;
   const project=(x,z,h=0)=>{
    const dx=x-tx,dz=z-tz,depth=dx*sin+dz*cos;
    const k=scale*2250/(2250-depth*forward-(h-43)*up);
    return [cx+k*(dx*cos-dz*sin),cy+k*(depth*up-h*forward)];
   };
   ctx.clearRect(0,0,width,height);
   for(let n=-30;n<=30;n++){
    const a=n*48;
    const c=n%4?'#dbe6f3':'#c9dbef';
    line([project(a,-1800),project(a,1290)],c,.9);
    line([project(-1900,a),project(1900,a)],c,.9);
   }
   for(let i=-4;i<=4;i++)for(let j=-4;j<=4;j++){
    const [x,y]=project(i*192,j*192);
    line([[x-3,y],[x+3,y]],'#88a7ce',1.2);line([[x,y-2],[x,y+2]],'#88a7ce',1.2);
   }
   // Routes are illustrative. Direction changes from collecting evidence to issuing a plan.
   sites.slice(0,4).forEach(([x,z],i)=>{
    ctx.save();ctx.globalAlpha=visibility(i)*(1-.65*close);
    const c=i===selected?'#1456f1':'#5486c2';
    for(const d of [-5,5]){
     const route=[[x+d,z],[x+d,z*.72],[x*.42+d,z*.19],[0,0]];
     const p=route.map(([a,b])=>project(a,b,1));
     line(p,'#fafcff',5*scale);line(p,c,1.9*scale);
     let travel=(clock*.41+i*.23+(d>0?.46:0))%1;
     if(phase>1)travel=1-travel;
     const q=(t)=>{let v=Math.min(.999999,t)*3,a=Math.floor(v);return p[a].map((x,j)=>mix(x,p[a+1][j],v-a))};
     const point=q(travel);
     line([q(Math.max(0,travel-.045)),point],'#2a63ef',4*scale);
     circle(point,3.8*scale,'#1454e9');circle(point,2*scale,'#fff');
    }
    ctx.restore();
   });
   const sorted=sites.map(([x,z],i)=>({x,z,i})).sort((a,b)=>(a.z-b.z)*cos+(a.x-b.x)*sin);
   sorted.forEach(({x,z,i})=>{
    const center=i===4,active=i===selected,hot=hover===i;
    const [sx,sy]=project(x,z,43),k=scale*2250/(2250-((x-tx)*sin+(z-tz)*cos)*forward);
    hits[i]=[sx,sy,76*k,76*k];
    if(visibility(i)<.01){hits[i]=[0,0,-1,-1];return}
    if(sx< -170*k||sx>width+170*k||sy< -180*k||sy>height+180*k)return;
    ctx.save();
    ctx.globalAlpha=Math.max(0,visibility(i));
    const theta=center?.786+.09*Math.sin(clock*.56):.564;
    const a=Math.cos(theta),b=Math.sin(theta);
    const P=(X,Z,Y)=>project(x+X*a-Z*b,z+Z*a+X*b,Y);
    const rect=(X,Z,Y,U,V)=>[P(X,Z,Y),P(U,Z,Y),P(U,V,Y),P(X,V,Y)];
    const floor=(r,y,c,b,l=1)=>path(rect(-r,-r,y,r,r),c,b,l);
    function box(w,d,h,y,top,front,side,stroke='#263f64',lw=.85){
     const l=P(-w,d,y),m=P(w,d,y),r=P(w,-d,y),L=P(-w,d,y+h),M=P(w,d,y+h),R=P(w,-d,y+h);
     const shade=(c,v,w)=>Array.isArray(c)?grad(v,w,...c):c;
     path([l,m,M,L],shade(front,L,m),stroke,lw);
     path([m,r,R,M],shade(side,M,r),stroke,lw);
     path(rect(-w,-d,y+h,w,d),shade(top,L,R),stroke,lw);
    }
    const ring=(r,H,s,e,c,w)=>{
     let points=[];for(let j=0;j<=80;j++){let v=mix(s,e,j/80);points.push(P(r*Math.cos(v),r*Math.sin(v),H))}
     line(points,c,w)
    };
    const [bx,by]=P(0,0,0);
    ctx.save();ctx.translate(bx,by+6*k);ctx.scale(k,k*up);
    const shadow=ctx.createRadialGradient(0,0,12,0,0,111);
    shadow.addColorStop(0,'#12397b66');shadow.addColorStop(.65,'#254b8c29');shadow.addColorStop(1,'#2c579b00');
    ctx.fillStyle=shadow;ctx.fillRect(-115,-115,230,230);ctx.restore();
    if(center){
     ring(107,1,0,Math.PI*2,'#94bafc',1.5);
     ctx.setLineDash([2,5]);ring(120,1,0,Math.PI*2,'#3f79ed',1.5);ctx.setLineDash([]);
     for(let j=0;j<4;j++){let v=j*1.57+clock*.4;ring(107,1,v,v+.41,'#1d60f4',3*k)}
     box(63,63,10,2,'#e8f3ff','#628acb','#204292','#3059a6');
     box(56,56,7,13,'#aaceff','#357aff','#1656e8','#2165ed');
     box(60,60,8,20,['#fff','#b4d2ff'],'#b3d1fe','#658dd4','#3465b4');
     floor(47,29,'#7fa7fa','#366bdb');floor(41,30,'#2c69f7','#edfaff',2);
     const bob=4*Math.sin(clock*1.6);
     box(45,45,86,45+bob,['#71ddff','#2673fd'],['#4ea6ff','#1846ff','#0725b9'],['#194de8','#0f2198'],'#143fcd',1.3);
     for(let j=-40;j<45;j+=10){
      line([P(j,45,45+bob),P(j,45,131+bob),P(j,-45,131+bob)],'#e6f9ff36',1);
      line([P(45,j,45+bob),P(45,j,131+bob),P(-45,j,131+bob)],'#e6f9ff36',1)
     }
     for(let r of [35,25,15])floor(r,132+bob,r===15?'#f2ffff':'#8acbff40','#defaff',1.5*k);
     line([P(-45,45,131+bob),P(45,45,131+bob),P(45,-45,131+bob)],'#edffff',2*k);
     line([P(45,45,131+bob),P(45,45,45+bob)],'#93e6ff',1.8*k);
     for(let j=0;j<3;j++){
      const y=75+bob+j*10;
      line([P(-14,45,y+5),P(0,45,y),P(14,45,y+5)],'#fff',3.4*k)
     }
    }else{
     if(active||hot){
      floor(63,0,'#4281ff21','#275efd',2*k);
      for(let j of [-1,1])for(let l of [-1,1])line([P(j*49,l*68,1),P(j*68,l*68,1),P(j*68,l*49,1)],'#1457ea',3*k);
     }
     const edge=active?'#0e47d7':'#415775';
     box(52,45,6,2,'#9eb5d9','#6681aa','#3c5885',edge);
     box(48,41,4,8,'#99c5ff',active?'#155eff':'#4d739a',edge,edge);
     for(let j=0;j<3;j++){
      const y=13+j*23;
      box(49,42,20,y,['#fcffff','#d5e5fb'],['#f5faff','#abc2e0'],['#9eb9dd','#728eb5'],edge,1);
      path([P(-45,42,y+3),P(45,42,y+3),P(45,42,y+17),P(-45,42,y+17)],'#132a4d');
      for(let m=-40;m<2;m+=4)line([P(m,42,y+6),P(m,42,y+14)],'#647f9f',1.35*k);
      for(let m=-34;m<24;m+=4)line([P(49,m,y+5),P(49,m,y+15)],'#46638b',1.4*k);
      for(let m=0;m<3;m++){
       const on=Math.sin(clock*(3+m)+j*8+i+m)>-.6;
       circle(P(36-8*m,42,y+10),2.4*k,m===0?'#34f6b0':on?'#58cfff':'#50637a')
      }
      line([P(-47,42,y+19),P(47,42,y+19)],'#fff',1*k)
     }
     box(49,42,3,79,['#fff','#eaf4ff','#c4d7f3'],'#b7d1fa','#8aa9d4',edge);
     path(rect(-43,-36,82.2,43,36),null,'#a5bbd8',1);
     for(let m=-29;m<31;m+=5)line([P(-37,m,83),P(-25,m,83)],'#88a2c5',1.6*k);
     const O=P(7,0,83),U=P(37,0,83),V=P(7,30,83);
     ctx.save();ctx.transform((U[0]-O[0])/30,(U[1]-O[1])/30,(V[0]-O[0])/30,(V[1]-O[1])/30,...O);
     ctx.font='bold 39px Arial';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillStyle=active?'#1658e3':'#38537e';ctx.fillText('0'+(i+1),0,2);ctx.restore();
    }
    ctx.restore();
   });
   markers.forEach((m,i)=>{
    const [x,y]=hits[i];const offset=i===4?0:(i%2?1:-1)*scale*88;
    m.style.left=x+offset+'px';m.style.top=(i===4?y+scale*110:y)+'px'
   });
  }
  requestAnimationFrame(frame);
  return update
 }
 return {mount,pal}
})();
