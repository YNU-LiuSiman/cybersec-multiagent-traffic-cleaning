/* Local SVG scene. Node surfaces, lights and buses share an isometric ground plane. */
const circuit = (() => {
 const loop=(n,f)=>Array.from({length:n},(_,i)=>f(i)).join('');
 const coords=[[220,151],[720,151],[220,367],[720,367]];
 const pal=['#ff8346','#65ded8','#ffc67d','#b6a0ff'];
 let seed=641;
 const random=()=>((seed=(seed*1664525+1013904223)>>>0)/4294967296);
 const grad=(name,colors,x=1,y=0)=>`<linearGradient id="${name}" x2="${x}" y2="${y}">${colors.map((c,i)=>`<stop offset="${i/(colors.length-1)}" stop-color="${c}"/>`).join('')}</linearGradient>`;
 const defs=`<defs>
  ${grad('steel',['#404754','#6c7785','#252b35','#4a515e'],.75,1)}
  ${grad('plate',['#3c434d','#252a32','#15181d'],.3,1)}
  ${grad('shadeL',['#536071','#282e39','#181f29','#353b48'])}
  ${grad('shadeR',['#252c37','#11151d','#10131a','#38414c'])}
  ${grad('lid',['#57616d','#343c48','#262d38','#414a56'],.9,.5)}
  ${grad('copper',['#702e17','#ff742c','#ffe2a3','#ff5f21','#ac3612'])}
  ${grad('cap',['#ff5012','#ff8b36','#ffefb5'],.1,1)}
  ${grad('glassL',['#ff6e20','#fa3c09','#ff6e28','#ffb95b'],.4,1)}
  ${grad('glassR',['#ffb056','#ff5c13','#ba2705','#ff9133'],1,.9)}
  <radialGradient id="hot"><stop stop-color="#ffcf70" stop-opacity=".85"/><stop offset=".31" stop-color="#fe6b0c" stop-opacity=".64"/><stop offset="1" stop-color="#ff5108" stop-opacity="0"/></radialGradient>
  <radialGradient id="shadow"><stop stop-color="#000"/><stop offset=".58" stop-color="#020406" stop-opacity=".86"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>
  <filter id="bloom" x="-80%" width="260%" y="-80%" height="260%"><feGaussianBlur stdDeviation="4"/></filter>
  <filter id="soft" x="-80%" width="260%" y="-80%" height="260%"><feGaussianBlur stdDeviation="9"/></filter>
  <pattern id="mesh" width="6" height="6" patternUnits="userSpaceOnUse"><circle cx="1.5" cy="1.5" r=".9" fill="#030610"/><circle cx="1.5" cy="2.6" r=".45" fill="#646877"/></pattern>
  <pattern id="floorgrid" width="86" height="43" patternUnits="userSpaceOnUse" x="40" y="1">
    <path d="M0 0L86 43M86 0L0 43" stroke="#9dafc2" stroke-width=".7" opacity=".14"/>
    <circle cx="43" cy="21.5" r="1.05" fill="#758297" opacity=".35"/>
  </pattern>
 </defs>`;
 const diamond=w=>`M0 ${-w*.5}L${w} 0 0 ${w*.5} ${-w} 0Z`;
 function plate(w,h,y,top,trim='#818a9a',l='url(#shadeL)',r='url(#shadeR)'){
   const d=w/2;
   return `<g transform="translate(0 ${y})" stroke-linejoin="round">
   <path d="M-${w} 0V${h}L0 ${d+h}V${d}Z" fill="${l}" stroke="#0c1015"/>
   <path d="M${w} 0V${h}L0 ${d+h}V${d}Z" fill="${r}" stroke="#0c1015"/>
   <path d="M-${w} ${h-1.5}L0 ${d+h-1.5} ${w} ${h-1.5}" fill="none" stroke="#90a5c4" opacity=".28" stroke-width=".8"/>
   <path d="${diamond(w)}" fill="${top}" stroke="${trim}" stroke-width="1.1"/>
   <path d="M-${w} 0L0 ${d} ${w} 0" stroke="${trim}" fill="none" stroke-width="1.3"/>
   </g>`
 }
 function server(active){
   const c=active?'#ff8147':'#75e4de';
   const slot=`<g transform="matrix(1 .5 0 1 -56 0)">
      <rect x="4" y="3" width="45" height="8" rx="1.2" fill="#11171f" stroke="#545965" stroke-width=".6"/>
      <path d="M8 7h11" stroke="${c}" stroke-width="2.4"/><path d="M8 7h11" stroke="${c}" stroke-width="5" filter="url(#bloom)"/>
      ${loop(8,j=>`<path d="M${24+j*3} 5v4" stroke="#48515d"/>`)}
      <rect x="50" y="5" width="2" height="2.6" fill="${c}"/></g>
      <g transform="matrix(1 -.5 0 1 0 28)"><rect x="5" y="2.6" width="46" height="8" rx="1" fill="#090d14"/>
      ${loop(13,j=>`<path d="M${8+j*2.55} 4v5" stroke="#373e49" stroke-width="1.4"/>`)}
      <circle cx="44" cy="6.5" r="1.2" fill="${c}"/><circle cx="48" cy="6.5" r="1.2" fill="#879ab6"/></g>`;
   return `<g class="unit">
     <ellipse rx="108" ry="51" cy="11" fill="url(#shadow)"/>
     ${active?`<ellipse rx="121" ry="60" cy="6" fill="url(#hot)" opacity=".54"/>
     <path d="${diamond(92)}" fill="#ff6d1810" stroke="#ff7736" opacity=".4" stroke-dasharray="4 4"/>
     <path d="${diamond(81)}" stroke="${c}" stroke-width="2.2" fill="none"/>
     <path d="${diamond(81)}" stroke="${c}" stroke-width="4" fill="none" filter="url(#bloom)"/>`:''}
     ${plate(72,6,-5,'url(#plate)',active?c:'#4a505c')}
     ${plate(63,4,-10,'url(#steel)',active?'#ff945f':'#5e6976')}
     ${loop(3,j=>`<g transform="translate(0 ${-23-16*j})">
       ${plate(56,14,0,'url(#lid)',j===2?'#98a4af':'#616979')}
       ${slot}
     </g>`)}
     <g transform="translate(0 -55)">
       <path d="${diamond(49)}" stroke="#788494" fill="url(#plate)" stroke-width=".7"/>
       <path d="${diamond(42)}" stroke="#141a21" fill="url(#mesh)"/>
       <path d="${diamond(25)}" fill="#353d49" stroke="#6c7580"/>
       <g transform="scale(.65 .35)" fill="none" stroke="${active?'#ffc08e':'#cbd3dd'}" stroke-width="3.6"><path d="M-18-3 0-13 18-3 0 7zM-18 5 0 15 18 5"/></g>
       ${[[-46,0],[46,0],[0,23],[0,-23]].map(([x,y])=>`<circle cx="${x}" cy="${y}" r="1.1" fill="#b2b5bc"/>`).join('')}
     </g>
   </g>`
 }
 function cube(w,h,y,op){
   const d=w/2;
   return `<g transform="translate(0 ${y})" stroke="#ffda98" stroke-linejoin="round" stroke-width="1.4">
    <path d="M-${w} 0L0 ${d} ${w} 0V${h}L0 ${d+h} ${-w} ${h}Z" fill="#ff4a10" fill-opacity=".19"/>
    <path d="M0 -${d}V${h-d}L${w} ${h}M0 ${h-d}L-${w} ${h}" fill="none" stroke-opacity=".7"/>
    <path d="M-${w} 0V${h}L0 ${h+d}V${d}Z" fill="url(#glassL)" fill-opacity="${op}"/>
    <path d="M${w} 0V${h}L0 ${h+d}V${d}Z" fill="url(#glassR)" fill-opacity="${op}"/>
    <path d="${diamond(w)}" fill="url(#cap)" fill-opacity="${op+.09}"/>
   </g>`
 }
 const hub=`<g transform="translate(470 261)">
  <ellipse rx="197" ry="87" fill="url(#shadow)"/>
  <ellipse rx="160" ry="74" fill="url(#hot)" opacity=".65"/>
  <ellipse rx="161" ry="80.5" fill="none" stroke="#f48542" stroke-width=".8" opacity=".32"/>
  <g transform="scale(1 .5)"><circle class="orbit" r="154" fill="none" stroke="#ff9c5c" stroke-width="2" stroke-dasharray="2 8" opacity=".52"/>
   <circle class="orbit" r="163" fill="none" stroke="#ffa66e" stroke-width="3" stroke-dasharray="13 81 6 100 48 94" opacity=".8"/></g>
  ${plate(121,10,-8,'url(#steel)','#757986')}
  ${plate(111,6,-14,'#261b14','#ff8733','url(#copper)','url(#copper)')}
  ${plate(114,13,-27,'url(#plate)','#7a706a')}
  ${[-1,1].map(i=>`<g transform="matrix(${i} .5 0 1 0 30)">${loop(25,j=>`<rect x="${6+j*4.2}" y="3" width="1.9" height="7" fill="${j%8===0?'#ffae72':'#0c1016'}"/>`)}</g>`).join('')}
  ${plate(98,8,-35,'url(#steel)','#998b82')}
  ${plate(92,6,-40,'#2f211b','#ff8a37','url(#copper)','url(#copper)')}
  <path d="${diamond(82)}" transform="translate(0 -40)" fill="none" stroke="#ffd09c" stroke-width="2"/>
  <ellipse rx="148" ry="132" cy="-89" fill="url(#hot)" opacity=".68"/>
  <g class="hovercore" data-act="hub" style="cursor:pointer"><title>查看协调器追问</title>
   ${cube(43,46,-117,.98)}
   ${cube(62,65,-127,.35)}
   ${cube(77,78,-134,.26)}
   <g transform="translate(0 -134)">
    ${loop(6,i=>`<path d="${diamond(77)}" transform="translate(0 ${(i+1)*11})" fill="none" stroke="#ffeabc" opacity=".25" stroke-width=".8"/>`)}
    ${[-1,1].map(i=>`<g transform="matrix(${i} -.5 0 1 0 38.5)">${loop(8,j=>`<path d="M${(j+1)*8.55} 0v78" stroke="#ffdda3" stroke-width=".7" opacity=".4"/>`)}
    ${loop(80,j=>`<rect x="${Math.floor(random()*18)*4+3}" y="${Math.floor(random()*18)*4+3}" width="2" height="2.3" fill="#fff3b4" opacity="${random()*.8}"/>`)}</g>`).join('')}
    <path d="${diamond(77)}M0 38.5V116.5" stroke="#ffefb4" fill="none" stroke-width="2"/>
    <path d="${diamond(77)}M0 38.5V116.5M-77 0V78L0 116.5 77 78V0" stroke="#ffab37" fill="none" stroke-width="6" filter="url(#bloom)"/>
    <path d="${diamond(69)}" stroke="#ffefbf" fill="none" stroke-width="1.2"/>
    <g fill="#fff2cd">${[[77,0],[-77,0],[0,-38.5],[0,38.5],[0,116.5],[77,78],[-77,78]].map(([x,y])=>`<circle cx="${x}" cy="${y}" r="2.3"/>`).join('')}</g>
   </g>
  </g>
  ${loop(57,i=>`<rect class="ember" x="${random()*198-99}" y="${-45-random()*158}" width="${i%3?1.4:2.6}" height="2" fill="#ffb963" opacity=".6" style="animation-delay:-${random()*5}s"/>`)}
 </g>`;
 const ground=`<rect x="-250" y="-200" width="1440" height="844" fill="url(#floorgrid)"/>
 ${loop(4,i=>`<g transform="translate(470 258) scale(${i%2?1:-1} ${i<2?-1:1})">
 ${loop(39,j=>{
   const x=45+Math.floor(random()*445), y=x*.5 + (j%2?-1:1)*(42+Math.floor(random()*145));
   return `<path d="M${x} ${y}l26 -13h${15+Math.floor(random()*61)}l${j%2?180:120} ${j%2?90:-60}" fill="none" stroke="#7c8b9d" stroke-width=".8" opacity="${.07+random()*.2}"/><circle cx="${x}" cy="${y}" r="1.8" fill="#90a3be" opacity=".35"/>`
 })}</g>`)}`;
 const satellite=[server(false),server(true)];
 function scene(step,sel){
  const paths=coords.map(([x,y],i)=>{
    const a=sel===i?'#ff8846':step===2?'#ffbb79':'#73dcd8', rev=(step===2||step===3);
    return `<g transform="translate(470 258) scale(${i%2?1:-1} ${i<2?-1:1})">
      ${[-13,-7,0,7,13].map((n,j)=>{
        const d=`M0 ${n}L126 ${63+n}H158L250 ${109+n}`;
        return `<path d="${d}" stroke="#080b0e" stroke-width="4" fill="none"/>
          <path d="${d}" stroke="${a}" stroke-opacity="${j===2?.9:.43}" stroke-width="${j===2?1.8:1}" fill="none"/>
          <path d="${d}" class="transfer ${rev?'outbound':''}" stroke="${a}" stroke-width="${j===2?2.6:1.6}" stroke-dasharray="${j===2?'17 161':'4 174'}" opacity=".95" fill="none" style="animation-delay:-${.57*j+i*.31}s"/>`
      }).join('')}
      <path d="M0 0L126 63H158L250 109" stroke="${a}" stroke-width="8" opacity=".41" filter="url(#bloom)" fill="none"/>
      <path class="transfer ${rev?'outbound':''}" style="animation-delay:-${.38*i}s" d="M0 0L126 63H158L250 109" fill="none" stroke="#fffce2" stroke-linecap="round" stroke-dasharray="3 175" stroke-width="3.5"/>
    </g>`
  }).join('');
  return `<svg class="scene" viewBox="0 0 940 450" aria-label="四节点协同关系图">${defs}${ground}${paths}${hub}
   ${coords.map(([x,y],i)=>`<g data-node="${i}" class="machine" transform="translate(${x} ${y})"><title>节点 0${i+1}</title>${satellite[+(i===sel)]}<rect x="-78" y="-93" width="156" height="137" fill="transparent"/></g>`).join('')}
  </svg>`
 }
 return {scene,pal};
})();
