// Each illustration has a 1024 × 512 viewBox. The host supplies the traveller
// as #hero. All lighting, engraved marks and silhouettes are local geometry.
const dark='#070f22', blue='#183855', ice='#91e5eb', white='#e4fff5', gold='#ffbf6c'
const fill=id=>'url(#crypt-'+id+')'
const path=(d,color=dark,stroke='none',width=1)=>`<path d="${d}" fill="${color}" stroke="${stroke}" stroke-width="${width}"/>`
const line=(d,color=ice,width=2)=>path(d,'none',color,width)
const rect=(x,y,w,h,color)=>`<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${color}"/>`
const oval=(x,y,rx,ry,color)=>`<ellipse cx="${x}" cy="${y}" rx="${rx}" ry="${ry}" fill="${color}"/>`
const group=(transform,body,opacity=1)=>`<g transform="${transform}" opacity="${opacity}">${body}</g>`
const at=(x,y,s,body,ang=0)=>group(`translate(${x} ${y}) rotate(${ang}) scale(${s})`,body)
const repeat=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('')
const both=body=>body+group('scale(-1 1)',body)
const hero=(x,y,s)=>at(x,y,s,'<use href="#hero"/>')
const glow=(x,y,w,h,warm=false)=>oval(x,y,w,h,fill(warm?'fire':'mist'))
const cut=fill('hatch'), stone=fill('brick')
const defs=`<defs>
  <linearGradient id="crypt-night" x2="0" y2="1">
    <stop stop-color="#0d1634"/><stop offset=".45" stop-color="#30547c"/>
    <stop offset="1" stop-color="#88d1d8"/>
  </linearGradient>
  <linearGradient id="crypt-dawn" x2="0" y2="1">
    <stop stop-color="#484374"/><stop offset=".48" stop-color="#e47764"/>
    <stop offset=".84" stop-color="#ffbf6c"/><stop offset="1" stop-color="#ffecac"/>
  </linearGradient>
  <linearGradient id="crypt-iron" x2=".65" y2="1">
    <stop stop-color="#b5faff"/><stop offset=".24" stop-color="#4aabbe"/>
    <stop offset=".46" stop-color="#21496f"/><stop offset="1" stop-color="#0b172e"/>
  </linearGradient>
  <radialGradient id="crypt-mist">
    <stop stop-color="#bafff9"/><stop offset=".22" stop-color="#69e1ed" stop-opacity=".68"/>
    <stop offset="1" stop-color="#3684ac" stop-opacity="0"/>
  </radialGradient>
  <radialGradient id="crypt-fire">
    <stop stop-color="#fff8c3"/><stop offset=".28" stop-color="#ffbb65" stop-opacity=".85"/>
    <stop offset="1" stop-color="#ff6731" stop-opacity="0"/>
  </radialGradient>
  <pattern id="crypt-hatch" patternUnits="userSpaceOnUse" width="23" height="27" patternTransform="rotate(31)">
    <path d="M1 -1V28M7 -1V28M17 4V22" stroke="${dark}" opacity=".6" stroke-width="2"/>
    <path d="M4 -1V28M20 3V24" stroke="${dark}" opacity=".45"/>
  </pattern>
  <pattern id="crypt-brick" width="155" height="82" patternUnits="userSpaceOnUse">
    ${rect(0,0,155,82,'#132a47')}
    ${line('M0 1H155M0 42H155M22 0v40M104 42v40M43 42l-5 7 5 8-11 9 3 5M138 0l-10 7 6 9-5 5',dark,4)}
    ${path('M27 5H94L35 9ZM109 47H152L110 51ZM3 48H66L0 50Z','#35617b')}
    ${path('M17 41H0V27ZM103 82H59L92 75L87 67L102 54ZM155 41H96L155 22Z',cut)}
  </pattern>
</defs>`

// Deterministic scratches keep a saved page and its preview identical.
function texture(n,x,y,w,h,color,axis=0,length=28) {
  const d=repeat(n,i=>{
    const dx=x+(i*4397%997)*w/997, dy=y+((i*i*43+307*i+83)%991)*h/991
    const r=2+(47*i%73)*length/73
    return `M${Math.round(dx)} ${Math.round(dy)}l${Math.round(r)} 0 -${Math.round(r/2)} ${1+i%3}Z`
  })
  return group(`rotate(${axis} ${x+w/2} ${y+h/2})`,path(d,color),.47)
}

function sky(x,y,r,h=512,sun=false) {
  return rect(0,0,1024,h,fill(sun?'dawn':'night'))+glow(x,y,r*3.6,r*3.6,sun)+
    oval(x,y,r,r,sun?'#fffbd4':'#fffbdc')+texture(54,0,5,1024,h*.65,white,-8,5)+
    group('',path('M-20 118L83 95L110 98Q146 65 202 90L260 80L226 100L408 94L183 122L253 125L0 140ZM654 106L770 90L823 70L892 70L960 41L1024 38V98L942 97L977 109L790 116L836 102Z',sun?'#683c62':blue),.57)+
    texture(42,0,h*.22,930,h*.5,sun?'#ffe6a0':ice,-5,153)
}

function floor(y) {
  return rect(0,y,1024,520-y,dark)+glow(550,y,592,192)+
    repeat(6,i=>path(`M0 ${y+i*i*7}H1024v${i+2}H0Z`,dark))+
    repeat(15,i=>path(`M${430+i*13} ${y}L${(i-7)*186+520} 520h12Z`,dark))+
    texture(135,0,y,995,510-y,'#81b2cd',0,58)
}

function gate() {
  const female=path('M1 0Q-32 -7 -42 28L-39 37L-49 54L-38 56L-36 70L-16 73Q-8 91 -23 103L-56 127L-60 176L-33 153L-55 228L13 208L44 151L55 207L64 189L61 127L33 98L21 76Q71 112 84 174Q88 116 49 59Q37 4 1 0Z','#527e91')+
    path('M-42 28L-21 26L-2 15L-15 36L-7 48L8 32L13 68L4 54L1 91L15 115L-18 114L-31 103L-19 96L-8 77L-4 66L-36 70L-38 56L-49 54L-39 37Z','#a3ced1')+
    path('M-35 35L-16 36L-28 41ZM35 31L23 56L38 106L69 138L39 80ZM-54 124L-18 141L21 120L-17 152L-59 133ZM0 160L38 136L-16 205L-37 216Z',blue)+
    line('M31 51Q35 88 65 115M-55 141L-18 163L21 133M-36 121L-12 128L6 118','#9bd5dd',2)
  return sky(330,128,68)+
    path('M0 64L60 80V122L137 139V157L170 167V213L228 216V244H288V237H312V268H449V231H520V282H699V205H754V174H781V211H816V164H840V112L952 49H1024V460H0Z','#253c5c')+
    path('M0 36L124 66V102L154 117V167L175 170V147L207 158V314L255 322V283L284 286V337L409 342L480 410H0ZM783 402V307L835 286V252L862 245V146L916 103V136L963 111V48L1024 13V430Z',stone,dark,8)+
    path('M128 314V202Q89 143 46 181V318ZM884 290V199Q904 132 933 160V289ZM382 318V181L416 90L449 183V308Z')+
    path('M405 209V173L413 165L418 174V209Z',gold)+glow(411,191,47,58,true)+floor(385)+
    path('M555 92L623 18L694 94L742 380L513 380Z',dark,ice,4)+
    path('M555 92L623 18L664 93L693 360L513 377Z','#315771')+
    path('M555 92L623 18L664 93L621 75L558 112L531 364L513 377Z','#6a9aa8')+
    path('M664 93L694 94L742 380L694 372ZM569 113L646 91L676 344L538 356Z',cut)+
    line('M555 91L664 93L694 369M567 112L648 108L676 349L541 357Z','#73a4b3',3)+
    oval(610,182,54,58,blue)+line('M559 191A53 56 0 1 1 656 208','#9cc6cd',3)+
    at(608,133,.89,female)+path('M517 310L575 278L563 260L638 217L570 264L582 282ZM655 114L640 153L645 162L623 198L651 161L646 150Z')+
    path('M492 353L715 348L778 369L774 391L816 409V435H450V409L489 386Z',stone,dark,6)+
    path('M451 409L491 384L715 379L669 406ZM491 353L715 348L693 368L493 373Z','#47788d')+
    line('M493 352L710 348M453 409L665 405',ice,3)+
    hero(303,462,.83)+path('M0 405L119 440L156 478L318 512H0ZM677 512L782 469L866 457L914 397L986 387L1024 332V512Z')+
    texture(203,-20,-180,1060,890,ice,-65,53)
}

function doorway() {
  const inside='M-63 12V-112Q-63 -188 0 -228Q63 -188 63 -112V12Z'
  return path('M-88 0V-127Q-87 -216 0 -264Q87 -216 88 -127V0Z',dark,'#43788f',4)+
    path(inside,fill('night'),ice,4)+
    both(path('M7 -219Q63 -178 62 -112V4H7Z',stone,dark,4)+
      path('M6 3V-216L17 -201V-11L61 -24V3Z',cut)+
      repeat(6,i=>group(`translate(0 -115) rotate(${i*13})`,line('M61 0H84','#708ca5',3))))+
    path('M-68 -121Q-66 -192 0 -233Q66 -192 67 -121L59 -131Q48 -186 0 -213Q-47 -184 -58 -133Z','#4d8299')+
    path('M0 -271L15 -251L0 -218L-15 -251Z','#3c6681',dark,3)+
    path('M0 -261L5 -250L0 -235L-5 -250Z',ice)+
    oval(0,-96,17,16,dark)+oval(0,-96,10,9,blue)+line('M0 -96v-178M-74 5H76',ice,2)
}

function hall() {
  return rect(0,0,1024,512,stone)+glow(510,187,527,380)+
    repeat(7,i=>path(`M${i*168-10} 0L497 120L${i*168+106} 0Z`,'#102039'))+
    path('M0 86Q512 18 1024 86V98Q512 38 0 98Z')+floor(382)+
    repeat(5,i=>at(122+195*i,383+(i-2)**2*3,1.18-.068*Math.abs(i-2),doorway()))+
    texture(46,-30,381,1060,91,ice,0,108)+
    group('',path('M133 0L386 0L726 419L226 461ZM766 0H845L558 389H517Z','#88ddf0'),.1)+
    bothColumns()+hero(328,488,.62)+
    path('M0 460L96 442L149 469L225 484L234 512H0ZM853 512L912 480L991 464L1024 424V512Z')
}

function bothColumns() {
  return group('translate(512 0)',both(
    path('M458 0V42L438 51L451 72V395L422 420V469L386 499V512H512V0Z',dark)+
    line('M438 50L500 48M454 73V389L422 425H480M425 440H504','#315472',5)))
}

function cell() {
  const root=path('M0 0C24 79 -49 142 -5 200Q20 229 4 252Q43 227 3 179C-19 136 38 94 33 0Z')+
    path('M-20 109Q-37 166 -72 181Q-93 201 -84 233Q-106 199 -75 172L-11 83ZM1 172Q16 193 49 200Q75 214 68 245Q64 214 32 211L8 194Z')+
    line('M12 13C19 62 -26 152 -3 178M0 186Q11 201 19 202','#487584',2)
  return rect(0,0,1024,512,dark)+rect(230,0,794,387,stone)+
    path('M104 512L663 4L733 3L451 512Z','#244760')+
    path('M104 512L663 4L733 3L451 512Z',cut)+floor(396)+
    path('M0 0H685L527 42L436 49L415 73L384 68L367 109L312 115L285 214L208 226L172 319L265 399L314 459H0Z')+
    path('M717 0H1024V406L856 431L925 370L912 286L921 232L850 170L833 82Z')+
    path('M624 17L736 0L669 89L583 83Z',white)+
    group('',path('M584 80L716 24L398 456L60 481Z',ice),.31)+
    group('',path('M679 25L696 22L357 463L205 477Z',white),.36)+
    glow(650,74,241,186)+glow(332,451,256,40)+
    repeat(9,i=>at(462+i*53,-15,1.43-i%3*.37,root,(i-3)*6))+
    at(758,-97,2,root,-22)+at(307,-165,2.6,root,13)+
    texture(64,239,127,461,318,white,-42,7)+hero(365,464,.8)+
    path('M0 337Q129 360 178 419T340 491Q184 462 116 497L0 474ZM522 512C629 498 581 433 792 449L737 465Q889 463 892 344L959 275L910 429L1024 362V512Z')+
    line('M988 283Q917 344 900 400T689 469Q591 492 686 512M0 381Q149 365 187 445T355 494','#275674',6)
}


// Blade coordinates run from the guard at the origin to the point at x=380.
function sword() {
  return path('M-123 -8H-12V8H-123Z','#553740',dark,4)+
    repeat(8,i=>line(`M${-109+11*i} -8l-6 16`,gold,3))+
    path('M-136 0L-125 -17L-103 -12L-103 12L-125 17Z','#ba7045',dark,4)+
    path('M-132 0L-116 -7L-110 0L-116 7Z',ice)+
    path('M-6 -18L62 -26L306 -16L380 0L306 16L62 26L-6 18Z','#5ecbdd','#d7fff9',4)+
    path('M12 0L380 0L304 14L64 23L10 16Z','#1d77a0')+
    path('M5 -15L62 -22L313 -12L381 0L304 -6L62 -10Z',white)+
    path('M12 0L65 -5L330 0L65 6Z',ice)+
    repeat(5,i=>path(`M${69+24*i} 0l8 -6 9 6 -9 6Z`,white))+
    bothGuard()+
    path('M-21 0L-1 -24L46 0L-1 24Z','#e3884d',dark,4)+
    path('M-14 0L0 -16L34 0L0 16Z','#13527f',gold,3)+
    path('M-8 0L1 -9L20 0L1 9Z',white)
}

function bothGuard() {
  const half=path('M-21 0L-17 -32L10 -53L48 -66L23 -39L15 -8Z','#b86c45',dark,5)+
    path('M-16 -27L12 -51L47 -64L14 -45L-9 -16Z','#fff3ac')+
    line('M-8 -27L29 -53',gold,4)
  return half+group('scale(1 -1)',half)
}

function swordsman(x,y,s,strike=false) {
  return at(x,y,s,
    '<use href="#legs"/><use href="#torso"/><use href="#hood"/>'+
    path('M20 -132Q10 -117 21 -95L41 -81L74 -92L63 -114L38 -108L32 -128Z','#272238',dark,5)+
    at(strike?104:89,strike?-119:-121,strike ? .61 : .55,sword(),strike?-19:-32)+
    path('M51 -116L65 -124L81 -112L77 -96L62 -91L50 -98Z','#904729',dark,3)+
    line('M56 -111L66 -98M62 -115L72 -102','#441c21',3)+
    line('M53 -115L64 -122L73 -116','#ffab5d',2))
}

function tomb() {
  return rect(0,0,1024,512,stone)+
    path('M201 399V0H821V399Z')+glow(511,201,565,417)+
    group('translate(512 170)',repeat(26,i=>group(`rotate(${i*13.85})`,
      path('M0 0L-9 324L12 333Z','#baf7f7'),.15)))+
    '<circle cx="512" cy="156" r="199" stroke="#4f96ad" stroke-width="4" fill="none"/>'+
    group('translate(512 156)',repeat(54,i=>group(`rotate(${i*360/54})`,path('M0 180L3 201L-3 201Z',ice))))+
    group('translate(512 0)',both(
      path('M301 0H512V461L303 387V370H356V339L333 311V102L297 76Z',stone,dark,9)+
      path('M326 0H414L373 337L344 311V103L311 70Z',cut)+
      line('M318 93H429M334 109V300M317 336H413M307 362H456','#386482',6)))+
    floor(407)+glow(504,181,470,148)+
    path('M141 322L206 267L803 267L871 318V350L835 358L814 471H215L190 355L141 349Z',stone,dark,8)+
    path('M144 321L207 270L807 270L871 321Z','#5b9bad')+
    path('M218 283L770 282L814 305L194 306Z','#285374')+
    path('M146 328H868V348H146ZM199 355H830L817 377H213Z')+
    line('M148 318H866M157 333H857M212 466H808',ice,5)+
    repeat(9,i=>at(263+i*63,407,.95,
      path('M0 -38L28 0L0 36L-28 0Z',blue,'#618098',3)+path('M0 -26L6 0L0 16L-6 0Z',dark)))+
    path('M0 426L157 431L221 464H765L864 439L1024 426V512H0Z')+
    glow(512,312,344,59)+texture(58,214,34,596,238,white,-63,11)+
    at(370,170,1.4,sword(),-3)+
    path('M615 160L702 157L709 117L715 156L765 157L716 163L710 187L704 164Z',white)
}

// The guardian faces the traveller at the left edge. The crest, breastplate
// diamond and torn mantle are shared by both encounters and the dawn farewell.
function guardian(bow=false) {
  const metal=fill('iron')
  const helmet=
    path('M-20 15Q-5 -36 95 -32L70 -20Q135 -35 183 -12L128 -14Q179 -6 207 13Q118 -10 65 3T16 41Z','#428aa2',dark,4)+
    line('M-2 21Q23 -39 153 -19M52 -3Q99 -19 159 -8',ice,3)+
    path('M-68 109L-73 49L-63 19L-31 -4L12 -6L55 17L71 70L52 119L-12 159Z',metal,dark,7)+
    path('M-73 49L-26 20L-30 -4L-20 -10L-9 26L-21 60L56 37L67 63L-12 96L-64 74Z')+
    path('M-80 56L-53 50L-25 65L31 48L8 75L-29 86L-79 67Z','#041129')+
    path('M-70 59L-43 62L-34 72L-68 65ZM-29 72L18 56L-18 76Z',white)+
    path('M-78 78L-28 71L47 75L31 117L-25 149L-78 105Z','#316882',dark,4)+
    path('M-78 80L-29 70L-25 150L-78 103Z','#4b9eaa')+
    path('M-29 77L32 82L9 122L-23 142Z',cut)+
    repeat(4,i=>line(`M${-14+11*i} 89l${-2+i} ${37-i*5}`,dark,5))+
    line('M-69 37L-58 17L-34 5M-73 80L-29 72L30 77M-29 75L-26 140M42 35L56 54',ice,3)+
    glow(-21,68,65,24)
  const shoulder=path('M44 176L104 107L153 109L199 146L221 204L173 250L120 259L95 199Z',metal,dark,7)+
    path('M48 172L108 116L150 117L114 135L86 168L141 178L171 246L127 251L95 201Z',cut)+
    path('M62 164L102 121L148 115L178 139L116 128Z','#95d9de')+
    line('M107 186L171 164L208 183M126 207L174 186L210 202M135 226L176 209L195 217',dark,7)+
    line('M111 181L172 159L209 178M128 201L174 181L206 197M138 222L176 204L196 213',ice,3)
  return path('M-140 153L122 123Q286 158 302 298L262 266Q350 278 411 395L342 368L375 426Q234 388 241 489L183 445L197 540L112 481L92 531L57 462L-20 564L-67 470L-119 517L-115 455L-260 507Q-159 424 -199 362Z','#0a203b',ice,4)+
    path('M146 184L246 351L203 327Q283 366 315 398L240 385L204 436L176 335L127 279ZM-119 188L-164 399L-151 446L-101 417Z','#235477')+
    path('M91 274L182 383L121 351L160 483L42 346L34 507L-92 356L-154 464L-119 295Z',cut)+
    both(shoulder)+
    path('M-120 157L-43 122L111 158L136 207L100 292L93 353L-8 400L-94 343L-104 269L-139 203Z',metal,dark,8)+
    path('M-15 161L114 180L123 206L91 328L-10 387Z','#15395d')+
    path('M-15 163L112 169L125 206L97 330L-13 382Z',cut)+
    both(line('M0 268L102 217M0 301L94 252M0 335L93 285M0 371L90 324',dark,11))+
    both(line('M0 264L102 213M0 297L94 248M0 331L93 281M0 367L90 320','#72b4c5',3))+
    path('M-129 122L-88 159L-6 176L101 140L138 127L98 186L-4 223L-106 187Z',metal,dark,8)+
    line('M-129 125L-81 165L-7 181L101 146L138 130',ice,4)+
    path('M-6 158L23 205L-5 265L-38 208Z',dark,ice,4)+
    path('M-6 179L8 208L-5 243L-24 209Z',white)+glow(-7,208,52,71)+
    (bow?at(-84,35,.96,helmet,-32):at(-12,4,.96,helmet,-5))
}

function spirit() {
  return rect(0,0,1024,512,stone)+path('M147 0H916L949 511H132Z')+
    glow(592,212,566,501)+
    group('',path('M300 0H346L106 443H-100ZM521 0H727L490 446H319Z',ice),.2)+
    floor(438)+at(654,62,1.07,guardian())+
    path('M534 271L443 306L386 287L349 241L389 200L433 224L497 192Z',fill('iron'),dark,8)+
    line('M454 229L432 275M481 222L459 287M510 221L484 283',dark,7)+
    at(383,247,1,
      rect(-10,-127,20,427,dark)+rect(-6,-123,4,415,ice)+
      path('M0 -249L37 -154L16 -162L11 -118H-11L-15 -155L-38 -143Z',fill('iron'),dark,5)+
      path('M0 -249L-2 -159L-27 -157Z',white)+
      line('M-16 -116H18M-12 -103H17',ice,4),-7)+
    repeat(4,i=>at(380+i*2,221+i*15,1,path('M-23 -9L18 -10L24 2L-17 8L-26 0Z','#418fa2',dark,4)))+
    texture(83,9,363,1014,115,ice,-4,103)+
    path('M0 501Q100 461 417 489L596 514ZM565 512Q791 403 1073 432L829 474L932 463L650 512Z','#15314b')+
    swordsman(171,509,1.01)
}

function impact(x,y) {
  return at(x,y,1,glow(0,0,225,174,true)+repeat(54,i=>group(`rotate(${i*137.5})`,
    path(`M${i%4*12} 0l${36+i*57%222} 2 -${i*12%66} ${i%6+1}Z`,i%2?white:gold)))+
    path('M-137 -13L-21 -7L-44 -67L-6 -17L26 -105L7 -17L111 -26L10 2L58 75L4 13L-43 82L-18 13Z',white))
}

function battle() {
  return rect(0,0,1024,512,dark)+glow(546,265,712,517)+
    path('M0 53L336 239L179 216L360 304L132 277L342 404L584 512H0Z','#b13828')+
    path('M0 113L211 227L61 206L245 254L70 250L311 369L128 326L380 456L297 436L486 512H0Z','#ff6829')+
    path('M0 89L224 242L67 215L275 306L84 264L313 375L194 343L425 505H0Z',cut)+
    at(915,19,1.73,guardian(),18)+
    texture(117,-62,-38,1190,646,ice,-27,156)+
    at(499,229,1.36,
      rect(-79,-12,580,24,dark)+rect(-80,-7,576,5,'#65b9d2')+
      path('M-331 0L-123 -42L-65 -27L-30 -30L-66 0L-30 31L-121 37Z','#17395c',dark,7)+
      path('M-328 0L-122 -38L-66 -24L-33 -26L-81 -3Z',ice)+
      path('M-295 0L-110 -16L-61 0L-97 16Z',dark)+
      line('M-14 -18V18M-3 -18V18M11 -18V18',ice,4),36)+
    at(267,387,1.77,sword(),-34)+impact(507,226)+
    texture(73,-74,-126,1104,718,gold,-28,84)
}


function freed() {
  return sky(414,273,121,323,true)+
    path('M0 200L102 244L224 221L313 283L430 298L612 260L767 187L1024 292V398H0Z','#805269')+
    path('M0 341L288 294L414 314L587 297L705 248L978 305L1024 292V431H0Z','#513857')+
    rect(0,328,1024,122,'#a55f61')+texture(86,0,322,990,89,'#ffce8c',0,65)+
    glow(421,342,189,78,true)+texture(64,285,320,241,90,'#fff9bf',0,38)+
    path('M0 0H177L149 19L143 64L124 92V342L163 381L124 426H0ZM1024 0H905L933 70V329L853 412H1024Z',stone,dark,6)+
    path('M0 418L163 394L221 407L389 429L492 408L580 410L688 387L835 397L944 355L1024 349V512H0Z')+
    at(655,163,.70,guardian(true),-19)+
    at(476,252,.60,sword(),90)+
    path('M356 444L381 397L444 382H563L615 406L640 469L570 485H397Z',stone,dark,6)+
    path('M370 413L443 380L568 383L624 411L523 427Z','#af7566')+
    line('M369 413L439 382H567M461 390H488',gold,4)+
    path('M419 428H561L564 452L533 457L524 468L447 462Z',cut)+
    hero(244,461,.89)+texture(54,83,414,821,77,'#b76b4d',-3,31)+
    repeat(6,i=>at(195+52*i,132-i*47%91,1-i*.083,path('M-16 -7Q0 -5 0 8Q2 -3 14 -7Q3 -4 1 13Q-6 -1 -16 -7Z'),i*18%40-18))
}

function victor() {
  const bolt=path('M697 -20L627 124L668 105L601 240L627 217L617 255L725 72L669 93L762 -14Z',white)+
    path('M624 211L540 107L561 111L447 19L574 116L550 109L644 199ZM655 92L702 73L824 13L721 86Z',white)
  return rect(0,0,1024,512,dark)+glow(628,204,650,503)+
    at(593,48,1.03,guardian(),-9)+
    path('M817 0L774 114L851 83L741 171L821 165L681 235L748 237L661 294L853 257L735 400L860 331L772 430L1024 464V0Z','#153455')+
    repeat(126,i=>{
      const x=622+i*109%425, y=3+i*i*61%473
      return at(x,y,.25+i*11%21/14,path('M-10 0L-6 -13L12 -10L17 3L-7 6Z', [white,blue,ice,dark][i%4]),-i*139)
    })+
    group('',bolt,.6)+
    swordsman(87,572,1.66,true)+impact(624,251)+glow(624,229,176,216)+bolt+
    repeat(57,i=>at(495+i*163%529,(i*59+13)%508,.3+(i%13)/15,path('M-10 0L-2 -2L0 -14L2 -2L10 0L1 2L0 14L-2 2Z',white)))+
    texture(70,245,39,802,374,white,-31,72)
}

function waves(y) {
  return rect(0,y,1024,522-y,'#12284a')+
    repeat(12,i=>path(`M0 ${y+16*i}q112 -26 259 -7t242 1t246 -11t277 -6v${12+i}q-195 -12 -340 15t-427 -7t-257 24Z`,i%3?'#244863':'#2e6481'))+
    texture(218,0,y,999,516-y,'#70c7d5',0,71)
}

function escape() {
  const tower=path('M-20 0V-84L-25 -89L-18 -90L-4 -148L0 -149L19 -90L24 -87L18 -83V0Z')+
    line('M-3 -135V-176',dark,3)+path('M-4 -176Q-27 -184 -51 -169L-36 -169L-46 -162Q-18 -170 -4 -166Z','#79383f')
  return sky(647,124,64,325)+
    path('M0 119L75 197L139 187L212 247L278 232L335 248L389 206L659 293L805 267L874 203L1024 255V355H0Z','#34496c')+
    path('M0 172L84 152L131 176L213 164L369 201L421 266L493 282L469 327H0Z')+
    at(99,174,.82,tower)+at(166,186,1.13,tower)+at(220,194,.69,tower)+at(270,207,.89,tower)+
    path('M86 188V129H303V202ZM293 194V121L328 90L361 124V212Z')+
    path('M162 173L150 294L178 221L172 237L210 179ZM289 217L316 302L322 255L343 276L321 216ZM31 177L71 269L77 182Z',blue)+
    glow(161,114,75,73,true)+rect(157,103,9,21,'#ffdb85')+
    waves(312)+glow(624,357,199,100)+texture(114,518,308,172,124,white,0,52)+
    path('M0 453Q291 392 561 442L351 431L642 460L307 439Q481 463 0 486Z','#569fbb')+
    hero(750,447,.72)+at(678,405,.44,sword(),9)+
    path('M536 393Q745 442 938 381L891 442Q802 480 629 452Z',dark,'#bc7654',5)+
    line('M578 416Q750 453 900 410M621 437Q712 458 829 448','#804543',4)+
    path('M0 478Q84 455 199 484T475 477T786 464L703 482Q860 435 1024 457V512H0Z')+
    line('M566 470Q649 445 729 476M841 454Q915 425 993 434',ice,4)
}

function lost() {
  const lamp=line('M-43 -65C-80 -130 80 -130 43 -65',dark,12)+
    line('M-44 -65C-80 -131 81 -131 43 -65','#967362',4)+
    path('M-67 -39L-37 -73H31L68 -41L57 -30V65L72 77V93H-73V76L-61 66V-34Z','#6a4742',dark,7)+
    rect(-56,-31,107,98,'#173751')+rect(-43,-27,80,85,'#43809a')+
    path('M-34 -15L21 -28L-39 15ZM-38 33L33 -15L39 -5L-36 45Z','#91c4cb')+
    path('M-45 52L33 3V69H-46Z',cut)+
    path('M-39 64V43L-15 38V31H11V40L29 44V65Z')+
    line('M-30 -30V62M26 -26V60M-62 -30H56M-56 61H61M-8 34V25',dark,7)+
    path('M-60 -45L-36 -71H27L-27 -62L-29 -51H52L54 -44ZM-60 80L-51 73H47L-33 79Z',gold)
  return sky(213,118,46,201)+waves(189)+
    path('M0 177L138 199L245 305L486 416L569 397L796 291L1024 187V512H0Z','#132441')+
    path('M0 240Q124 217 243 275T461 321Q552 251 636 284Q844 346 1024 210V346Q846 387 716 382Q534 358 460 417Q365 449 177 353L0 370Z','#397895')+
    path('M0 258Q96 230 217 284Q169 231 91 217Q178 207 238 248T416 309L352 318Q300 286 240 297Q132 244 0 287ZM414 381Q648 244 813 331Q899 335 1024 270V299Q907 367 811 359L884 350Q771 377 669 351L716 345Q629 324 493 369L515 356Z','#75c9ce')+
    path('M0 360L113 338L218 366L176 344L351 386L463 412L522 398L632 352L771 366L898 332L1001 291L1024 276V315L918 361L952 355Q803 412 671 381T442 440L251 390L283 405L133 359L0 387Z','#bbede2')+
    texture(135,0,335,995,176,'#5386a4',-7,28)+
    texture(85,80,240,933,148,white,8,14)+
    oval(615,441,224,24,dark)+glow(545,438,135,36,true)+
    at(599,340,1.21,lamp,71)+
    path('M531 393Q493 355 425 382Q493 365 534 420L579 426L547 405L634 420L625 403L719 419L771 374L708 391L650 384L690 402Z',ice)+
    path('M0 461L65 436L128 463L249 477L288 512H0ZM752 512L847 461L879 465L985 379L1024 390V512Z')+
    repeat(35,i=>oval(63+i*61%912,450+i*i*37%65,i%9+3,i%4+2,dark))
}

const scenes={gate,hall,cell,tomb,spirit,battle,freed,victor,escape,lost}
export function cryptArt(id) {
  return Object.hasOwn(scenes,id)?defs+scenes[id]():''
}
