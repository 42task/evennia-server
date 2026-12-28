// The coast is built in depth, from the light behind the rock to spray and
// wood splinters in the foreground. A fixed seed keeps every exported copy alike.
function random(seed) {
  return ()=>((seed=Math.imul(1664525,seed)+1013904223>>>0)/4294967296)
}
const repeat=(n,make)=>Array.from({length:n},(_,i)=>make(i)).join('')
const d='#060d1c'
const path=(shape,color,stroke='none',w=1)=>'<path d="'+shape+'" fill="'+color+'" stroke="'+stroke+'" stroke-width="'+w+'"/>'
const line=(shape,color,w=1)=>path(shape,'none',color,w)
const group=(content,transform='',opacity=1)=>'<g opacity="'+opacity+'" transform="'+transform+'">'+content+'</g>'
const use=(id,x,y,s=1,rot=0)=>'<use href="#'+id+'" transform="translate('+x+' '+y+') rotate('+rot+') scale('+s+')"/>'

export const heroDefs=`
<radialGradient id="ember"><stop stop-color="#fff8a2"/><stop offset=".18" stop-color="#ff9b20" stop-opacity=".88"/><stop offset="1" stop-color="#ff6b16" stop-opacity="0"/></radialGradient>
<pattern id="cloth" patternUnits="userSpaceOnUse" width="5" height="8" patternTransform="rotate(22)"><path d="M0 0V8" stroke="#340c13" stroke-width="1.4"/></pattern>
<g id="lantern" stroke="#120d11" stroke-width="2.7">
 <path d="M-10 0 Q-8-26 0-26 Q10-27 10 0" fill="none"/>
 <circle r="52" cy="9" fill="url(#ember)" stroke="none"/>
 <path d="M-16 1L-9-6H8L17 0 13 23H-13Z" fill="#da7018"/>
 <path d="M-12 1H12L10 20H-11Z" fill="#ffce4a" stroke="#55271a"/>
 <path d="M-2 19Q-10 15 1 4L1 9Q9 20-2 19" fill="#fffed0" stroke="none"/>
 <path d="M-16 1H17M-8 1V21M7 2V22M-15 23H14" stroke-width="1.7"/>
</g>
<g id="legs" stroke="#080c19" stroke-width="4" stroke-linejoin="round">
 <path d="M-33-89 L-3-87 -12-43 -18-20 -7-13 -5-6 -45-4 -45-12 -35-26 -33-50 -38-61Z" fill="#242437"/>
 <path d="M-38-43L-12-46 -16-21 -4-13 -5-6 -44-5Z" fill="#462022"/>
 <path d="M-3-89L32-96 36-57 33-45 38-20 57-10 57-4 20-4 9-43 0-57Z" fill="#262337"/>
 <path d="M10-46L36-51 38-21 Q58-14 58-4H18Z" fill="#603424"/>
 <path d="M13-40L33-44M16-30L34-34 M-35-34L-18-35" fill="none" stroke="#aa6135" stroke-width="3"/>
 <path d="M-45-4H-6M20-4H58" stroke-width="7"/>
</g>
<g id="cape" stroke="#140e18" stroke-width="3.5" stroke-linejoin="round">
 <path d="M-35-147Q-64-94-122-63L-92-64 -101-50Q-61-67-51-61L-52-52Q-17-67 28-69L39-79Q19-111 37-148Z" fill="#b52e19"/>
 <path d="M-23-146Q-49-93-110-65L-80-71 -92-57Q-55-71-31-82L-34-71Q-11-83 4-110L-6-77 15-88 20-144Z" fill="#fa5419" stroke="none"/>
 <path d="M-32-146Q-63-91-113-65 M-28-130Q-62-82-88-76" fill="none" stroke="#ffa63d" stroke-width="2.2"/>
 <path d="M-34-114Q-53-92-89-64L-44-81 -57-66 -18-80 8-141Z" fill="url(#cloth)" stroke="none"/>
 <path d="M-16-144 Q-70-164-83-154 Q-126-137-157-169 L-142-151 -165-156 Q-133-131-107-134 L-118-128 Q-70-131-57-138 L-19-134Z" fill="#fd5516"/>
 <path d="M-150-160Q-129-138-99-147L-117-137Q-92-141-75-150L-31-139" fill="#af2114" stroke="none"/>
 <path d="M-140-155Q-112-139-78-154" fill="none" stroke="#ffba48" stroke-width="2.5"/>
</g>
<g id="hood" stroke="#150f1b" stroke-width="3.5" stroke-linejoin="round">
 <path d="M-35-137 Q-60-152-41-178 Q-37-193-12-202 L14-212 40-193 Q54-171 47-151L38-136Z" fill="#e84415"/>
 <path d="M-33-147Q-50-170-23-190L-32-177Q-17-193 15-209L40-190 29-191 43-176 27-186 18-169 -8-151Z" fill="#ff8021" stroke="none"/>
 <path d="M-42-172L-42-160 -26-139 9-141 -4-151 16-177 -23-155 -28-172 -33-157Z" fill="#992120" stroke="none"/>
 <path d="M-43-178Q-30-193-12-202L14-211 28-202" stroke="#ffd071" stroke-width="3" fill="none"/>
 <path d="M-16-153Q6-180 29-191L40-186 49-166 44-148 30-140 Z" stroke="#82201b" fill="#070b16"/>
 <path d="M-17-153Q12-181 29-189L42-181" fill="none" stroke="#ffac31" stroke-width="3.2"/>
 <path d="M-40-160L-34-181 -14-174 -21-159 8-163 -8-143Z" fill="url(#cloth)" stroke="none"/>
 <g stroke="none" fill="#fff89f"><ellipse cx="15" cy="-161" rx="2.7" ry="4.2"/><ellipse cx="37" cy="-164" rx="2.5" ry="4.2"/></g>
 <path d="M-41-150Q0-154 10-146L45-153 43-140 26-132 18-122 -12-128 -44-141Z" fill="#dd3918"/>
 <path d="M-39-148Q-19-148 12-142L41-149Q19-140 5-136Z" fill="#ff9732" stroke="none"/>
 <path d="M-12-136L14-129 37-142 11-133Z" stroke="none" fill="#8a241b"/>
</g>
<g id="torso">
 <path d="M-26-134L24-136 36-81 -35-66Z" stroke="#060c18" stroke-width="4" fill="#242538"/>
 <path d="M-20-140L19-77M-32-99L22-103" fill="none" stroke="#684029" stroke-width="8"/>
 <use href="#cape"/>
</g>
<g id="hero">
 <use href="#legs"/><use href="#torso"/><use href="#hood"/>
 <path d="M19-131 Q10-107 32-90L54-103 57-116 34-112 30-127Z" stroke="#070d19" stroke-width="4" fill="#28283a"/>
 <path d="M46-105L55-119 68-118 71-111 66-103 54-103Z" fill="#94512c" stroke="#110d13" stroke-width="3"/>
 <use href="#lantern" x="63" y="-80"/>
</g>`

const seascapeDefs=`
<linearGradient id="skyTone" x2="0" y2="1"><stop stop-color="#13273f"/><stop offset=".54" stop-color="#416584"/><stop offset="1" stop-color="#9bbacc"/></linearGradient>
<linearGradient id="waterTone" x2=".1" y2="1"><stop stop-color="#3e819e"/><stop offset=".38" stop-color="#12445e"/><stop offset="1" stop-color="#060e24"/></linearGradient>
<linearGradient id="vaultGlow" x2="0" y2="1"><stop stop-color="#05223b"/><stop offset=".7" stop-color="#0c99bb"/><stop offset="1" stop-color="#bff9f6"/></linearGradient>
<radialGradient id="halo"><stop stop-color="#a2fcff" stop-opacity=".92"/><stop offset="1" stop-color="#15bdeb" stop-opacity="0"/></radialGradient>
<pattern id="cut" width="6" height="9" patternTransform="rotate(33)" patternUnits="userSpaceOnUse"><path d="M0 0 V9" stroke="#060e1b" stroke-width="3.4"/></pattern>
<pattern id="brick" width="88" height="38" patternUnits="userSpaceOnUse"><path d="M0 0 H88M0 19H88M32 0V19M70 19V38" stroke="#040f1e" fill="none" stroke-width="3"/></pattern>
<g id="castleTop">
 <path d="M-32 16L-32-98 -39-108 -28-108 -6-166 -3-192 1-179 6-165 27-110 38-107 31-100 31 16Z" fill="#11243b" stroke="#080d19" stroke-width="4"/>
 <path d="M-21-109L-4-161 6-131 -4-145M-29-101H19L-24-93V0H-29Z" fill="#406685"/>
 <path d="M7-93L30-100V16H10Z" fill="#070d1d"/>
 <path d="M-6-179L0-202" stroke="#080d19" stroke-width="2"/>
 <path d="M-1-196Q-12-201-43-187L-28-187 -49-178Q-10-189 0-181Z" fill="#a43e26" stroke="#080d19" stroke-width="1.5"/>
 <path d="M-14-67V-79Q-10-90-6-79V-67 M4-69V-78Q7-88 10-78V-69" fill="#ffb83b"/>
</g>`

function clouds(r,moon) {
  return '<path fill="url(#skyTone)" d="M0 0H1024V512H0Z"/>'+
    '<circle cx="'+moon+'" cy="145" r="200" fill="url(#halo)" opacity=".36"/>'+
    '<circle cx="'+moon+'" cy="145" r="106" fill="#d4e6dd"/>'+
    repeat(68,()=>{
      const x=r()*1450-300,y=r()*340,t=r()*56+4,w=r()*400+50
      return group(path('M0 0 Q30-4 53-16 L79-14 Q131-49 159-29 L215-25 172-20 284-3 171-7 223 5 50 1 5 8 31 0Z',y<105?'#060e25':'#204063'),
        'translate('+x+' '+y+') scale('+w/275+' '+t/40+')',r()*.48+.15)
    })+path('M0 301L100 249 158 272 200 258 310 288 451 274 540 304 684 258 795 292 895 265 1024 276V341H0Z','#2c4c6b')
}
function water(r) {
  return path('M0 312H1024V512H0Z','url(#waterTone)')+repeat(520,()=>{
    const x=r()*1070-70,y=r()*202+310,w=2+r()*85
    return group(path('M0 0L'+w+' -3 '+(w*.57)+' 0 '+(w*.3)+' 2Z',r()>.46?'#9bd8dc':'#081827'),
      'translate('+x+' '+y+')',r()*.55+.08)
  })
}
function rain(r,n) {
  return repeat(n,()=>{
    const x=r()*1140-20,y=r()*580-65,w=r()*23+2
    return group(line('M'+x+' '+y+'l-'+w+' '+(2.25*w),'#e4f6f5',r()*1.6+.45),'',r()*.45+.06)
  })
}
function rock(r,x,y,w,h) {
  let shape='M0 0'
  for (let i=1;i<=10;i++) shape+=' L'+w*i/10+' '+(-r()*17)
  shape+=' L'+(w+13)+' 31 '+(w-12)+' 44 '+(w-28)+' 150 '+(w-60)+' '+h+' 0 '+h+'Z'
  return group(path(shape,'#0b182a',d,4)+line('M0-1L'+(w*.5)+' -13 '+(w-20)+' -19 '+w+' -15','#568ba6',6)+repeat(45,()=>{
    const x=r()*(w-30)
    return path('M'+x+' -7 l'+(r()*36)+' 12 -8 49 -3 -14 -10 '+(r()*h)+'Z',r()<.55?'#172c42':'url(#cut)')
  }),'translate('+x+' '+y+')')
}
function bridge(r) {
  const sag=x=>223-0.083*x+Math.sin(x/725*Math.PI)*72
  return repeat(49,i=>{
    const x=i*15,y=sag(x)
    return line('M'+x+' '+y+'v-'+(25+Math.sin(i)*2),d,2.1)+path('M'+x+' '+(y-5)+'l16 -1 -1 '+(r()*10+8)+' -14 -2Z',d)
  })+line('M'+repeat(146,i=>i*5+' '+(sag(i*5)-25)+' '),d,3)
}
function spray(r) {
  const foam='#8bc0cd'
  return group(path('M0 0Q-50-95-42-172Q-27-103 0-100L-15-155Q1-109 39-90Q120-63 175-110L145-76 211-90Q186-41 272-62Q356-80 368-24Q320-50 276-15L214-24 160-5 51 0Z','#39869e')+
    path('M0-93L-29-137Q-9-84 40-81L34-101Q46-76 72-74Q114-69 149-93L123-72 195-86Q180-63 238-55L169-55 184-68 99-43 124-65Q88-45 22-68L45-47 5-54Z',foam)+
    repeat(150,()=>{
      const x=r()*248
      return group(path('M0 0L4 -11 7-4Z',foam),'translate('+x+' '+(-r()*135-35+Math.sin(x/217*Math.PI)*39)+') rotate('+(-10+r()*80)+') scale('+(r()*.82+.35)+')')
    }),'')
}
function lookout(r) {
  return clouds(r,802)+water(r)+path('M373-15 L349 35 355 30 282 126 324 99 266 166 225 186 221 218 259 166 298 144 276 162 352 84 308 113 390 15Z','#dff6f8')+
    line('M310 124L352 111 370 122 418 103 464 110','#c1efff',2)+
    use('castleTop',953,162,.67)+use('castleTop',823,190,.68)+use('castleTop',882,162,.81)+
    rock(r,748,184,333,482)+group(bridge(r),'translate(78 19)')+rock(r,-54,269,286,318)+
    group(spray(r),'translate(238 516) scale(.67 .8)')+group(spray(r),'translate(800 525) scale(-.96 .94)')+
    use('hero',119,254,.7)+rain(r,470)
}
function injured() {
  // The shoulder is dropped, one knee drawn up, and his hand cradles the elbow.
  return path('M-132-6L-191 8 98 9 167-7 72-14Z',d)+
    path('M-17-39L14-52 62-39 108-29 113-48 127-42 134-18 125-9 47-12 -10-7Z','#2a2637',d,5)+
    path('M-4-35L41-78 59-75 82-31 103-23 104-8 66-6 46-49 23-15 -12-12Z','#33324a',d,5)+
    path('M61-43L81-52 86-29 105-25 108-11 68-6Z M94-33L111-33 110-49 126-47 135-15 109-16Z','#663723',d,4)+
    line('M66-36L82-43M71-25L86-30 M101-33V-19','#b47c42',3)+
    group('<use href="#torso"/>','translate(-8 65) rotate(-12)')+
    group('<use href="#hood"/>','translate(-86 37) rotate(26)')+
    path('M-17-64L21-65 46-44 27-27 -12-37 -25-42Z','#1d2236',d,4)+
    path('M-18-52L8-45 17-53 26-50 26-41 19-32 -12-39Z','#935231',d,3)+
    line('M-9-52L-15-39M-2-49L-7-38','#dea24b',2)+
    use('lantern',-136,-16,1,18)
}
function falling(r) {
  const sky=clouds(r,965)+water(r)
  return sky+group(rock(r,-20,5,306,544),'rotate(-6)')+
    group(rock(r,-120,417,949,230),'rotate(-3)')+
    group(injured(),'translate(486 356) scale(1.94)')+
    line('M125 -20L105 140 127 310','#0c101d',12)+repeat(18,i=>'<ellipse cx="'+(122-12*Math.sin(i*.19))+'" cy="'+(i*19)+'" rx="8" ry="16" fill="none" stroke="#36526a" stroke-width="4"/>')+
    group(path('M0 0L14 -9 166 5 142 10 160 17 26 26 14 21 28 16Z','#7e5a3a',d,6)+line('M20 2L138 9M31 21L87 15','#2b2230',2),'translate(810 28) rotate(53)')+
    repeat(85,()=>group(path('M0 0L10 -8 19 -1 3 9Z',r()>.5?'#284461':d),
      'translate('+(r()*970)+' '+(290+r()*210)+') scale('+(r()*.93)+') rotate('+(r()*90)+')'))+rain(r,370)
}

function crossing(r) {
  const horizon=clouds(r,714)+water(r)
  const footway=repeat(19,i=>{
    const x=i*64,offset=r()*38
    return group(path('M0 0L52 -6 81 80 24 96 26 85 13 87Z','#603825',d,6)+
      line('M1 6L49 1M8 11L29 81M29 6L56 68M30 81L57 78','#ac713b',3)+
      line('M14 8L28 54 22 31M36 8L54 68M28 71L67 68','#271f24',3),
    'translate('+(x-50)+' '+(366-x*.08+offset)+') rotate('+(r()*14-7)+')')
  })
  const hero=group(use('legs',0,0)+use('torso',0,0)+use('hood',0,0)+
    path('M18-129L33-131 48-110 84-104 79-85 34-89 17-104Z','#21293c',d,4)+
    path('M45-112L72-108 71-88 43-88 47-95Z','#643723',d,2)+
    line('M53-109L50-89M66-108L64-88','#ad733a',2)+
    use('lantern',-32,-63,.86,-8),'translate(499 377) rotate(6) scale(1.52)')
  const cords=repeat(7,i=>{
    const x=-38+i*178
    return line('M'+x+' '+(261-.116*x)+'l20 145',d,12)+line('M'+x+' '+(261-.116*x)+'l20 145','#687587',2)
  })
  const rail=line('M-8 262L1030 143',d,22)+line('M-8 257L1030 138','#8babb1',4)+
    repeat(106,i=>line('M'+i*10+' '+(257-1.15*i)+'l-6 10','#586578',3))
  const belt=path('M525 217Q577 207 600 188L605 207Q599 222 533 242Z','#824022',d,5)+
    path('M578 195 L588 183 609 180 618 221 601 235 590 226Z','#693525',d,4)+
    line('M586 201L612 196 615 218 591 225Z','#f7b257',4)+
    path('M607 175Q635 168 647 191L643 212 634 224 626 220 619 217Z','#743f27',d,5)+
    line('M622 183L631 215M631 182L640 210','#ca8545',3)
  return horizon+use('castleTop',960,258,.8)+rock(r,863,267,245,320)+
    line('M-5 130L1030 42',d,7)+line('M-5 378L1030 306',d,18)+footway+hero+cords+rail+belt+
    line('M-40 474L1059 371',d,17)+line('M-40 468L1059 365','#447085',4)+rain(r,490)
}

function arrival(r,withBelt=false) {
  const arch='M632 378V210Q632 121 745 54Q858 121 858 210V378Z'
  const ramparts=path('M380 365L432 0H1024V401Z','#182e46',d,8)+
    path('M380 365L432 0H1024V401Z','url(#brick)')+
    path('M411 357L430 0H485L465 345 M521 347L542-22H585L577 354 M901-9H1024V380H940Z','#0c192e',d,9)+
    path('M440 312L459 0 492 0 472 326 M934 0L953 0 1008 348 982 336Z','url(#cut)')+
    group(path(arch,'#030f1c','#486178',8),'translate(-210 -20) scale(1.28 1.18)')+
    group(path(arch,'#25415a','#0b5972',5),'translate(-104 -7) scale(1.14 1.09)')+
    path(arch,'url(#vaultGlow)',d,16)+path(arch,'none','#53d1d9',3)+
    repeat(10,i=>line('M'+(650+i*21)+' '+(166-Math.min(i,9-i)*20)+'v'+(86-11*Math.min(i,9-i)),'#061427',7))+
    '<ellipse cx="748" cy="317" rx="256" ry="186" fill="url(#halo)"/>'+
    repeat(6,i=>path('M'+(620-i*22)+' '+(322+i*17)+'l'+(254+i*41)+' 0 10 16h-'+(275+i*41)+'Z',i%2?'#173149':'#22546c',d,3)+line('M'+(625-i*22)+' '+(321+i*17)+'l'+(247+i*41)+' 0','#80d8e3',3))
  const cliff=path('M98 505L223 428 460 349 658 385 1024 385V520H44Z','#12314a',d,10)+
    repeat(77,()=>{
      const x=r()*770+242
      return path('M'+x+' '+(420+r()*90)+'l'+(r()*122)+' -6 -19 9Z',r()>.4?d:'#287387')
    })
  const cable=line('M-35 311Q68 301 220 238',d,14)+
    line('M-35 307Q68 297 220 234','#849fa7',3)+
    path('M200 453L206 211 236 198 227 446Z','#251e26',d,6)+
    line('M212 219L207 404M228 209L224 279','#885442',4)+
    line('M203 231L235 223M202 240L234 232M201 249L234 241','#566674',5)
  const belt=group(path('M-12 0Q-14-18 2-17L17-16 12 30Q11 71-38 85L-64 76Q-20 64-12 0Z','#884021',d,6)+
    line('M-8-9L12-11M4 22Q-2 61-35 73','#e78e49',3)+
    line('M-18 4H19V34H-18Z M0 35V18',d,11)+
    line('M-18 4H19V34H-18Z M0 35V18','#ffbc54',5),'translate(104 279) rotate(12)')
  return clouds(r,112)+water(r)+ramparts+cliff+cable+(withBelt?belt:'')+
    group(path('M0 0H46L22 71 25 141 10 126 -8 149Z','#6b4733',d,6)+line('M5 6L33-1 3 112 5 79M18 40L13 81','#ceb67b',3),'translate(61 356) rotate(-47)')+
    use('hero',438,445,1.48)+repeat(65,()=>'<circle cx="'+(610+280*r())+'" cy="'+(90+230*r())+'" r="'+(r()*2+1)+'" fill="#b4feff"/>')+rain(r,315)
}

export function coastArt(id) {
  const draw={coast:lookout,fall:falling,cross:crossing,east:arrival,eastBelt:r=>arrival(r,true)}[id]
  return draw ? '<defs>'+seascapeDefs+'</defs>'+draw(random(2337)) : ''
}
