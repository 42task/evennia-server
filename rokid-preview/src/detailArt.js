// Four close-ups for the bridge sequence. The coordinates of the hands,
// buckle and chain are local to their grip, so foreshortening can be varied.
const ink='#070f22', ice='#b4eafa', foam='#f5ffed'
const hide='#843e2a', rust='#d26a38', deep='#311e29'
const hatch='url(#cuts)', cross='url(#cross)', gold='url(#gold)'
const path=(d,fill=ink,w=0,col=ink)=>'<path d="'+d+'" fill="'+fill+'"'+(w?' stroke="'+col+'" stroke-width="'+w+'"':'')+'/>'
const line=(d,c=ink,w=3)=>path(d,'none',w,c)
const group=(at,body,opacity=1)=>'<g transform="'+at+'" opacity="'+opacity+'">'+body+'</g>'
const move=(x,y,r=0,s=1)=>'translate('+x+' '+y+') rotate('+r+') scale('+s+')'
const oval=(x,y,rx,ry,color)=>'<ellipse cx="'+x+'" cy="'+y+'" rx="'+rx+'" ry="'+ry+'" fill="'+color+'"/>'
const times=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('')
const wash=(name,colors,axis='x2="0%" y2="100%"')=>
  '<linearGradient id="'+name+'" '+axis+'>'+colors.map((c,i)=>'<stop offset="'+i/(colors.length-1)+'" stop-color="'+c+'"/>').join('')+'</linearGradient>'
const defs='<defs>'+
  wash('sky',['#0d1b3a','#285282','#80c2da','#264d7a','#101c39'])+
  wash('gold',['#fff8bd','#ffca61','#db7d30','#ffc063','#9e4e24'],'x2="85%" y2="75%"')+
  wash('hide',['#ba6032','#793622','#51272a','#a04c2b','#592d27','#281c26'])+
  wash('glove',['#c36034','#8f422a','#623026','#3d2329','#211a24'])+
  wash('metal',['#070e1e','#4e7399','#95c4d8','#385682','#1c3151','#0a1229','#2a4767'])+
  wash('hemp',['#f8d783','#a97449','#6a4234','#392329','#171522'])+
  '<pattern id="cuts" width="12" height="24" patternUnits="userSpaceOnUse" patternTransform="rotate(33)">'+
  path('M0 0H2L1 24H0ZM6 0H7L8.5 24H6Z')+'</pattern>'+
  '<pattern id="cross" width="13" height="23" patternUnits="userSpaceOnUse" patternTransform="rotate(-51)">'+
  path('M0 0H2L1 23H0ZM6 0H7L8.5 23H6Z')+'</pattern>'+
  '<filter id="tooth" x="-3%" y="-4%" width="106%" height="108%" color-interpolation-filters="sRGB">'+
  '<feTurbulence type="fractalNoise" baseFrequency=".18" numOctaves="2" seed="8" result="n"/>'+
  '<feDisplacementMap in="SourceGraphic" in2="n" scale="3.2" xChannelSelector="R" yChannelSelector="G"/></filter></defs>'

// A repeatable scatter keeps a saved page identical on every redraw.
function scatter(seed) {
  return n=>((seed=seed*16807%2147483647)/2147483647*n)|0
}

function rain(rand,count=90) {
  return times(count,()=>{
    const len=rand(95)+9
    return group(move(rand(1160)-50,rand(635)-80,21+rand(5)),
      path('M0 0L1 '+len+'l'+(len>80?2:1)+' -19Z',ice),.2+rand(50)*.01)
  })
}

function shore(rand) {
  return path('M-30 -30H1054V542H-30Z','url(#sky)')+
    path('M-30 121L208 97 116 125 377 96 308 119 580 84 424 126 820 59 695 98 1050 24V-20H-30Z','#0d2044')+
    times(45,()=>group(move(rand(1120)-100,rand(280)-20,-10),path('M0 0l'+(rand(230)+33)+' -8 -97 9Z',ice),.18))+
    path('M-20 175L60 211 84 260 143 254 231 342 275 353 339 418 623 462 804 269 821 242 865 247 892 204 955 182 974 132 1060 92V433H-20Z','#294d70')+
    path('M-20 223L34 247 94 328 114 315 176 393 291 438H0ZM769 441L897 314 916 273 967 261 1034 181V478Z','#172946')+
    path('M-20 330L84 390 185 388 243 425 442 436 669 397 811 378 922 333 1051 316V550H-20Z','#0e223d')+
    times(40,()=>group(move(rand(1120)-80,350+rand(180),-9),path('M-14 4L11 0 25 1 49 -6 45 -3 110 -6 42 0 30 4Z','#68b9cb'),.2+rand(52)*.01))+
    rain(rand)
}

function flare(x,y,angle=0,scale=1) {
  return group(move(x,y,angle,scale),path('M0 -46L5 -7 22 -22 9 -4 75 0 8 3 17 15 3 7 0 36 -5 6 -40 0 -7 -4Z',foam))
}

// Narrow twisted wires make up a steel hawser. Each strand has a separate
// inked contour, cool specular streaks and engraved underside.
function cable() {
  const strand = path('M-24 51Q14 25 7 -50L39 -50L47 -42Q52 24 19 53L-19 54Z','url(#metal)',5)+
    path('M8 -48L33 -48 23 -45 16 -44Q20 -21 9 9L11 -16 7 -4Z',ice)+
    path('M10 -25L36 -25 34 -20 24 -23 9 -19Z',foam)+
    path('M16 35Q35 21 38 -6L41 18 29 47 6 51 -8 48Z',hatch)+
    line('M22 -43Q22 -21 13 5M34 -41Q34 -17 25 1M30 9L19 24M17 30L3 43M-7 40L8 23M34 -33L33 -20',ink,1.6)
  return group('rotate(-9 510 164)',
    path('M-90 106H1140V219H-90Z',ink)+times(32,i=>group(move(41*i-110,162)+' skewX(-18)',strand)))
}

// Stitches sit in a dark channel below the edge of the leather.
function seam(x,y,n,step=15) {
  return line('M'+x+' '+y+'v'+(n*step),deep,5)+times(n,i=>group(move(x,y+step*i),
    path('M-2 2L1 0 2 9 -1 12Z','#ed9b5a')+line('M-2 0L2 2M-1 11H3',ink,2)))
}

function buckle() {
  const edge='M-119 -88Q-122 -110 -94 -111L95 -110Q116 -110 117 -91L121 91Q119 111 98 111H-98Q-119 111 -119 91Z'
  return line('M-119 -82L-119 99Q-119 121 -97 121H97Q121 121 121 99L119 -87', ink,41)+
    line('M-119 -82L-119 99Q-119 121 -97 121H97Q121 121 121 99L119 -87','#713423',28)+
    line(edge,ink,34)+line(edge,'url(#gold)',23)+
    path('M-129 -95Q-128 -115 -98 -120L-31 -118 -96 -113Q-120 -112 -129 -95M-129 -84L-125 -90 -124 -38 -127 10ZM109 -95L113 11 107 -2ZM-92 102H82L71 106 -18 108Z','#fff8bd')+
    path('M-111 -78L-109 80 -114 44 -116 87 -116 -29ZM103 -118L120 -105 125 -92 114 -93ZM-96 116L99 114 92 120 -83 122Z','#a44e21')+
    line('M-103 -101L-71 -101M-117 65L-116 -82M112 76L112 97 105 102M-90 110L-65 111M-38 111L42 111M-99 -117L-109 -110','#784125',2.6)+
    line('M-83 -121L-91 -114M-80 -121L-82 -117M-129 6L-117 -2M-127 13L-123 9M-122 75L-118 79M89 105L84 117M118 79L131 65M120 28L125 25',ink,2.3)
}

function punched(x,y) {
  return group(move(x,y),oval(0,3,13,13,'#d47a48')+oval(0,-1,13,13,'#43222a')+oval(0,-1,9,10,ink)+
    line('M-11 -12L-16 -18M11 -3L18 -4M3 16L8 20',deep,2))
}

function strap(rand) {
  const rear=path('M413 180Q397 88 442 77L597 39Q664 50 704 195L885 534H600Z',deep,12)+
    path('M417 139Q406 97 456 74L520 55 478 122Z',rust)+
    path('M536 213L745 125 841 154 1024 166 1057 528H654Z',ink,5)
  const back=path('M-90 -170Q-116 -94 -99 -11L-88 308H134L105 -97 63 -199Z','url(#hide)',10)+
    path('M-84 97L92 84 110 311 -87 310Z',hatch)+
    path('M97 123L115 361 83 348Z',rust)
  const face=path('M-103 -164Q-100 -212 -75 -232Q-13 -241 56 -237Q91 -226 92 -165L90 51Q93 142 47 215Q14 243 -32 237Q-99 204 -100 73Z','url(#hide)',10)+
    path('M-103 -173Q-99 -215 -74 -232Q-36 -240 56 -235L78 -213 57 -219 64 -211 -46 -212 -77 -204 -69 -211Z','#e8813c')+
    path('M-97 -176L-89 -202 -92 -208 -78 -228 45 -234 -42 -225 -73 -222Z','#ffe39a')+
    path('M-94 -159L-90 122 -97 85Z M75 -191L87 -167 87 95 64 182 76 31Z','#ee9e57')+
    path('M-89 -145L81 -119 87 -57 91 41 65 185 46 210 28 227 44 207 68 87 -74 61Z',hatch)+
    path('M-89 -167Q-31 -178 70 -155L59 -159 78 -151 33 -151 35 -149 -36 -156 -23 -158 -83 -162Z','#612e22')+
    path('M-96 -100L-76 68 -48 185 -77 123 -69 167 -91 134Z',deep)+
    line('M-94 -134Q-86 -159 -91 -199M-76 -202Q-13 -214 54 -208M78 -180L86 -71M-62 182Q-9 239 34 206','#572225',3)+
    seam(-75,-193,22)+seam(66,-192,22)+
    path('M-69 -93L68 -91 61 -75 -67 -71ZM-78 113H71L66 142 12 132 -72 140Z',deep)+
    times(5,i=>punched(0,(i-2)*71))+
    times(55,()=>group(move(rand(116)-60,rand(411)-213,rand(78)-40),path('M-1 0L2 -3 0 '+(4+rand(15))+'Z',rand(2)?deep:'#cb6f41'),.75))
  const tongue=path('M116 -8L122 13 14 16Q-7 13 -4 -3L6 -6Z',deep,8)+
    path('M121 -14L122 9 21 8Q2 9 -4 -2Q-4 -9 10 -10Z',gold,5)+
    path('M2 -6L112 -12 104 -8 38 -4 17 -2Z',foam)+
    path('M108 -17Q126 -23 134 -17L135 13 107 15Z',gold,5)+
    line('M111 -13L130 -15',foam,3)
  const sleeve=path('M724 431Q776 257 897 258L1064 188V542H680Z','#bf3418',9)+
    path('M735 432Q795 274 1009 243L912 289 964 274 848 349 863 323Z','#fe7129')+
    path('M805 351L929 283 878 331 1004 281 753 493 868 402 824 491 1044 350V533H716Z',ink)+
    path('M760 455L920 315 835 419 959 337 833 513 893 401Z','#e24018')+
    path('M934 240L1070 250 1011 274 1041 323 926 406 1002 308Z',hatch)
  const leather=group(move(583,306,-20),back+face+buckle()+tongue+flare(130,-6,4,.88))
  return shore(rand)+rear+cable()+sleeve+leather+
    path('M747 266L841 188 777 260ZM777 281L886 238 821 276ZM732 231L752 160 756 203Z',foam)+rain(rand,33)
}

// The bar passes behind the fingers and in front of the heel of the hand.
// This same grip is lit by the sky over the bridge and by the well mouth.
function wrist() {
  return path('M-158 85L148 88 286 311 789 90 492 719 -235 649Z',ink,11)+
    path('M-28 231Q-165 259 -238 493L-207 464 -273 621 159 708 760 242 394 321 638 132Q354 262 287 204L167 176Z','#d23b18',13)+
    path('M-30 244L-155 336 -123 319 -207 431 -114 372 -110 420 60 219M182 215L315 248 514 188 318 269 403 255 142 340Z','#ff7d26')+
    path('M-239 509L-76 325 -89 362 30 229 -84 411 7 327 -53 458 43 390 156 298 222 289 194 326 514 228 305 333 185 390 199 355 59 506 -111 521Z',ink)+
    path('M-189 398L-128 304 -6 235 -153 367ZM124 213L354 248 425 216 196 304ZM23 287L3 437 95 351Z',hatch)+
    path('M-110 112L116 47 245 237Q174 298 13 311L-57 295Z',deep,10)+
    path('M135 87L188 151 167 153 212 185 229 221 163 254 156 229 97 279Z',hide)+
    path('M138 88L223 192 165 147 143 134 107 188Z',rust)+
    line('M-50 222L78 303M11 197L106 299M36 188L92 214M181 182L148 241M135 211L104 266',ink,6)+
    path('M-143 98L153 44 191 147Q183 194 74 226Q-17 257 -79 224Z','url(#glove)',9)+
    path('M-88 175Q14 214 122 141L120 161 175 123Q103 213 -74 221Z',hatch)+
    path('M-81 199Q61 254 177 130L172 157Q53 268 -69 215Z','#311a23',4)+
    line('M-76 202Q-2 229 88 194M146 81L175 147 152 169','#d87536',4)+
    path('M-139 -93L108 -126Q148 -119 165 -12L164 98 139 131Q104 172 46 186L-29 191 -81 176 -107 141 -153 95 -159 39Z','url(#glove)',9)
}

function finger(x,y,angle,size) {
  return group(move(x,y,angle,size),
    path('M-38 -29L-41 -95Q-40 -119 -23 -130L-4 -134Q24 -134 33 -113L42 -73 39 -49 43 -8 38 17Q33 33 13 37L-12 37Q-33 33 -38 14Z','url(#glove)',7)+
    path('M-35 -89L-35 -109 -27 -121 0 -128 17 -124 29 -110 32 -93 10 -110 -21 -104Z','#c76834')+
    path('M-37 -103L-31 -121 -11 -132 12 -129 -5 -123 -19 -122Z','#ffd795')+
    path('M-36 -80L-22 -112 -20 -81 -15 -91 -24 -56 -13 -31 -9 -10 5 5 8 25 20 32 -8 34 -35 20Z',deep)+
    path('M-37 -82L-21 -102 -6 -85 12 -79 -3 -66 28 -70 0 -52 -18 -37 7 -10 33 -11 21 26 -23 23 -38 8Z',hatch)+
    path('M-25 -55L-19 -64 19 -65 36 -83 25 -65 35 -64 29 -58 10 -54 18 -60Z')+
    path('M-19 -54L20 -57 28 -52 7 -52 0 -49ZM5 -101L13 -82 7 -81ZM-11 -26L15 -33 33 -27 8 -28Z','#bb613a')+
    path('M26 -104L36 -92 32 -82 32 -42 29 -48 21 -68Z','#ea9859')+
    line('M-26 -83L-27 -37 -24 -22M-29 -92L-24 -106M-21 -113L-8 -117M18 -112L23 -103M2 -24L29 -21M-27 1L-15 21',ink,2.5)+
    line('M-32 -106L-35 -91M-33 -84L-32 -75M-29 -67L-30 -62M-10 -131L9 -130',ice,2))
}

function fist() {
  return finger(-137,14,-12,.75)+finger(-74,3,-8,.94)+finger(-2,-2,-3,1.08)+finger(75,0,1,1.03)+
    path('M-107 56Q-70 127 59 139L24 99 -49 70 -59 48Z',hatch)+
    path('M142 121L96 149Q51 157 16 129L-30 79 -48 48Q-55 29 -38 14Q-22 2 6 13L59 36Q65 40 82 15L95 -9Q109 -39 135 -37Q154 -35 166 -9L178 38 169 94Z','url(#glove)',9)+
    path('M-41 31L-30 16Q-16 7 22 21L49 36 14 33 -25 30 -33 39ZM78 42L101 -11 119 -30 141 -28 111 -7 100 11 120 -2Z','#cc6a33')+
    path('M-45 36Q-38 5 -5 15L-32 22ZM102 -11Q123 -46 149 -21L139 -24 122 -22Z','#ffe1a5')+
    path('M-37 39L-22 56 9 73 28 75 59 97 47 79Q96 104 131 33L122 52 142 24 139 76 117 120 100 138 46 135 18 116 -14 82Z',deep)+
    path('M-39 39L-22 55 7 68 41 77 59 72 88 89 158 9 164 48 140 111 105 142 34 131Z',cross)+
    path('M-25 54L18 67 35 54 64 62 48 62 38 59 28 80ZM45 126L88 142 72 148 39 136 4 111 43 129 12 95ZM135 58L166 7 157 42 172 25 152 103 149 72 136 98Z')+
    line('M-40 37L-24 52 -2 59 20 62M31 51L37 65M44 52L62 55M106 77L130 34M153 -10L168 41M149 53L134 81',ink,3)+
    line('M-35 34L-24 43M-17 48L-7 52M99 -8L110 -22M150 -20L162 2M165 10L169 26','#f7ad60',3)+
    line('M-151 74L-126 86M-112 111L-67 143M-39 143L6 168M-78 88L-21 122M-43 119L-18 144',ink,4)
}

function braid(rand) {
  const segment = path('M-36 42Q-7 11 6 -30L25 -57Q43 -61 69 -44L72 -29Q52 19 25 54L8 58 -23 52Z','url(#hemp)',6)+
    path('M18 -46L34 -56 56 -51 61 -44 27 -33 18 -21 21 -32 6 -12Z','#e5ae65')+
    path('M13 -31L30 -56 43 -55 33 -50 22 -33ZM31 -23L65 -43 52 -28 41 -16 40 -22Z',ice)+
    path('M-10 31Q18 24 46 -30L35 -6 54 -18 10 54 -12 49Z',hatch)+
    path('M56 -14L27 36 10 51 20 53 37 45Z')+
    line('M18 -43Q7 -1 -19 29M31 -37Q19 -6 -1 16M44 -45L28 -16M25 -5L12 12M16 23L-2 38M47 -7L31 21',deep,2.7)
  const chunks=times(26,i=>{
    const x=(i-13)*46
    return group(move(x,-x*x*.00073,Math.atan(-.00146*x)*180/Math.PI),segment+
      line('M23 -52Q'+(rand(100)-44)+' '+(-50-rand(55))+' -21 -45M-23 40L-29 54 15 '+(59+rand(15))+'L26 50',deep,2))
  })
  return path('M-605 -314Q0 220 605 -314V-219Q0 314 -605 -219Z')+chunks
}

function wind(rand) {
  const gust=path('M-48 77C225 2 210 235 501 83C257 240 201 22 -48 77M75 69Q205 96 263 126Q163 94 75 69M160 118Q376 265 680 56Q349 252 160 118Z',ice)
  return shore(rand)+group('rotate(-12 512 256)',gust+group('translate(644 105) scale(1 -1)',gust),.55)+
    group(move(485,255,-5,1.09),wrist()+braid(rand)+fist())+
    group('translate(-252 425) rotate(-4) scale(1.26 -.54)',gust,.72)+
    times(24,()=>group(move(rand(1024),rand(512),rand(65)-98,.25+rand(90)*.01),
      path('M0 -20Q1 -2 5 4C6 15 -7 13 -4 5Z',ice)+path('M0 2Q5 10 -2 9Z','#2e5e83')))+rain(rand,38)
}

// Staggered rings of masonry, viewed off axis from inside the shaft.
function well(rand) {
  const wall=['#4c7096','#355685','#284067','#1a3055','#13213e','#0f1d31','#142039']
  const frost=['#c4e9f4','#70b1d3','#4a7da5','#305387','#21375d','#20385c','#203450']
  const point=(t,r)=>[Math.round(760+r*(186*Math.cos(t)-35)), Math.round(131+r*(110*Math.sin(t)+5))]
  const courses=wall.map((stone,i)=>times(22,j=>{
    const angle=(j+i*.5)*Math.PI/11
    const r=1.32**i
    const pos=(u,v)=>point(angle+u*Math.PI/11,r*(1+v*.32))
    const poly=(fill,...points)=>path('M'+points.map(([u,v])=>pos(u,v)).join(' ')+'Z',fill)
    const chip=.18+rand(20)/100
    const outline=[pos(0,.16),pos(.08,.05),pos(.77,.01),pos(.96,.11),pos(.99,.8),pos(.87,1.02),pos(.4,.96),pos(.09,1),pos(-.01,.85)]
    return path('M'+outline.join(' ')+'Z',stone,4+i*.7)+
      poly(frost[i],[0,.15],[.08,.05],[.76,.01],[.95,.13],[.8,.2],[chip,.13],[.1,.24],[.04,.64])+
      poly('#101a35',[.14,.89],[.41,.72],[.35,.82],[.77,.6],[.86,.33],[.94,.23],[.97,.84],[.84,1])+
      poly(hatch,[.04,.45],[chip,.37],[.21,.75],[.87,.39],[.84,.92],[.07,.92])+
      (rand(4)?'':poly(ink,[chip,.06],[chip+.06,.4],[chip+.26,.52],[chip+.21,.87],[chip+.23,.59],[chip,.51]))+
      (rand(2)?'':poly(ink,[.12,.44],[.16,.32],[.27,.29],[.3,.38],[.21,.35]))
  })).join('')
  return path('M-20 -20H1044V532H-20Z')+
    oval(725,136,200,128,'#81bedc')+oval(754,126,152,95,'#acdfe8')+oval(760,121,111,75,'#ddfaf3')+
    path('M517 94L662 40 738 56 676 58 732 62 638 73 652 66 528 113M782 200L936 103 919 177 778 224 830 180Z','#699bcb')+
    path('M546 97L643 148 661 118 674 164 753 136 684 176 701 185 631 167 596 154 562 140Z','#174373')+
    path('M866 10L859 99 828 145 866 106 891 128 884 93 921 75 865 57Z',ink)+
    courses+rain(rand,50)
}

function link(open) {
  if (!open) return path('M-95 -20Q-70 -32 45 -26Q96 -27 102 -3Q98 17 79 22Q-75 29 -91 18Q-107 7 -95 -20Z','url(#metal)',8)+
    path('M-79 -8L41 -17 88 -12 45 -11 -11 -5 -1 -10Z',ice)+
    path('M-82 -22L-34 -27 -37 -14 -53 -13 -49 22 -83 18ZM30 22L36 -2 91 -9 73 18Z',hatch)+
    line('M-4 9L2 -5M6 8L9 -2M-65 -10L-68 -16M68 -14L75 -7',ink,3)
  const ovalLink='M-52 -49L50 -49C126 -50 125 49 49 49H-49C-118 52 -126 -46 -52 -49Z'
  return line(ovalLink,ink,42)+line(ovalLink,'url(#metal)',29)+
    path('M-82 -31Q-56 -47 -4 -40L-35 -36 -21 -33ZM36 -62Q96 -66 108 -21Q90 -52 45 -52Z',ice)+
    path('M-100 -15Q-104 -56 -41 -58Q-73 -54 -78 -36L-69 -42 -89 -26Z',foam)+
    path('M49 34Q91 31 92 -13L105 -1 85 41 50 59 -36 60 26 51 45 41Z',hatch)+
    path('M-82 35L-60 44 -28 41 -33 46 -2 45 -54 52Z',ice)+
    line('M-2 -64L-19 -36M5 -62L-3 -55M50 43L44 56M62 35L53 54M-89 -26L-72 -33M-109 8L-98 4',ink,3)
}

function chain(rand) {
  const links=times(13,i=>{
    const scale=.78**(i-3)
    return group(move(518*(1-scale),0,rand(9)-4,scale),
      i%2 ? link(true) : group('translate(-14 0) scale(1.22 1)',link(false)))
  })
  return well(rand)+group(move(392,278,-31,.91),wrist()+
    path('M456 -4L482 -14 498 -71 520 -64 488 7 459 10Z')+links+fist())+
    flare(727,56,-5,.65)+rain(rand,29)
}

function boot(rand) {
  const upper = path('M-302 -313L-48 -343Q3 -247 62 -208L73 -207 82 -187 99 -177 99 -159 119 -148 126 -127 205 -110 267 -99Q310 -91 354 -95Q429 -104 451 -60L451 -34 390 -7 242 -9Q125 -36 57 -12L-19 -16Q-27 -61 -34 -72L-27 -111 -50 -117 -66 -149 -82 -147 -102 -167 -95 -184 -131 -185 -149 -205 -142 -220Z','url(#glove)',11)+
    path('M-260 -311L-124 -272 -88 -225 -61 -220 -40 -169 13 -159 -8 -151 30 -97 -22 -115 -63 -148 -105 -173 -119 -208 -139 -208Z',deep)+
    path('M-154 -313L-48 -327 68 -207 4 -214 19 -201 -23 -203 -95 -239 -83 -226Z',hide)+
    path('M-89 -315L-40 -328Q-19 -269 51 -219L-6 -248 19 -219 -52 -242 -34 -242Z',rust)+
    path('M-42 -296L-23 -263 32 -226 -6 -264Z',ice)+
    path('M-24 -112L-85 -161 -23 -144 -74 -181 2 -133 -54 -203 21 -184 50 -132 66 -63 -20 -42 -16 -84Z',hatch)+
    path('M-118 -202L-39 -186 -12 -187 -23 -183 53 -150 -8 -165ZM81 -154L108 -143 62 -154 23 -180 48 -168 29 -185ZM-80 -141L-58 -132 -69 -125 -17 -110 9 -88 63 -64 -3 -78 -35 -108Z')+
    path('M-119 -210L-76 -213 -48 -201 -90 -205ZM-75 -168L-21 -153 -43 -168ZM51 -211L74 -202 86 -171 59 -185Z','#b65b33')+
    path('M-36 -120Q-20 -89 -28 -74L-24 -24 63 -25 103 -69 79 -104 44 -104 11 -120Z',deep,5)+
    path('M-11 -57L47 -50 30 -41 78 -32 32 -24 -22 -21 -24 -64Z',hatch)+
    path('M94 -120L167 -120 251 -89Q289 -83 336 -90L378 -80 396 -47 378 -22 219 -27 148 -43 90 -31Z',hide)+
    path('M68 -104L127 -128 171 -115 142 -111 176 -92 153 -98 206 -63 151 -72 184 -50 131 -47 89 -51Z',deep)+
    path('M65 -119Q112 -138 153 -120L111 -119 154 -89 126 -97 157 -72 107 -88 122 -76 97 -69 76 -98Z',hatch)+
    path('M134 -124L263 -95 307 -95 283 -83 303 -87 261 -73 214 -75 224 -82 202 -84 207 -90Z','#d5753e')+
    path('M176 -116L258 -98 309 -96 252 -91 225 -98Z',ice)+
    path('M194 -107L225 -84 203 -92 231 -67 180 -91 201 -87 165 -104ZM159 -89L180 -78 143 -78 173 -72 210 -52ZM253 -83L239 -65 211 -61 231 -73Z')+
    path('M303 -93Q322 -60 309 -7L407 -14 452 -34Q451 -110 303 -93Z','url(#glove)',6)+
    path('M317 -87Q412 -111 443 -64L418 -73 393 -78 406 -73 351 -79 375 -74 321 -74Z','#d97136')+
    path('M323 -91Q416 -103 440 -66L403 -86 360 -88Z',ice)+
    path('M321 -68L372 -53 367 -39 446 -54 451 -43 367 -22 316 -24Z',hatch)+
    line('M295 -89Q313 -64 301 -25M108 -63Q185 -26 291 -31M263 -77L247 -59M343 -59L372 -66M358 -51L391 -59',ink,3)+
    times(7,i=>line('M'+(292+Math.sin(i*.37)*5)+' '+(-86+8*i)+'l1 4','#e39254',2.5))+
    times(39,()=>group(move(125+rand(300),rand(32)-71,rand(36)-22),path('M0 2L13 0 5 3Z',rand(2)?'#eda464':deep),.62))
  const band=path('M-50 -105L-22 -69 109 -100Q118 -113 115 -142L81 -180 54 -200Q74 -162 42 -146Z','url(#glove)',6)+
    line('M-47 -104Q35 -128 61 -148M-28 -78Q29 -105 66 -107M69 -174L100 -140','#cb7546',3)+
    path('M-36 -87L-18 -91 -24 -85 -11 -94 42 -101 -26 -75Z',hatch)+
    group('translate(53 -118) rotate(-16) scale(.29 .23)',buckle()+
      path('M117 -8L102 13 0 7 -7 -7 28 -12 118 -15Z',gold,8))+
    times(2,i=>oval(-13+i*26,-104-i*7,5,5,ink))
  const sole=path('M-29 -34L14 -33Q114 -62 186 -42Q347 -17 446 -55L457 -48 461 -19 435 -8 423 -12 412 -3 387 1 371 -4 365 6 331 8 324 2 313 8 284 8 279 1 266 8 221 5Q145 -12 87 -7L79 8 -28 4Z',ink,7)+
    path('M-25 -30Q86 -60 194 -35Q354 -13 455 -49L455 -35Q335 -8 163 -33Q68 -44 -24 -22Z','#83513b')+
    path('M-24 -29Q91 -58 191 -35L146 -37 124 -41Q27 -37 0 -27M242 -30Q354 -12 451 -48L409 -33 377 -31 388 -29 338 -24Z','#e59551')+
    path('M-14 -13L77 -19 74 -11 46 -10 58 -9 -21 -1ZM187 -19L320 -10 284 -5 263 -9 264 -3Z','#362331')+
    times(26,i=>line('M'+(i*16-10)+' '+(-33-7*Math.sin(i*.25))+'l4 6',deep,2))
  return group(move(111,222,21,1.12),upper+band+sole)
}

function splitPlank(rand) {
  const grain=times(36,i=>group(move(-164+rand(310),2+i*4),
    path('M0 0l'+(100+rand(280))+' '+(4-rand(7))+' -42 2 -75 -1Z',i%4===0?'#e79856':ink),.85))
  const near=path('M-40 162L389 314 489 352 441 366 527 388 422 399 483 422 406 426 428 448 335 451 -40 310Z','#864337',7)+
    path('M-27 294L315 427 398 455 495 456 419 476 430 505 -54 341Z',deep,7)+
    path('M-46 157L438 341 496 340 434 362 481 378 311 348 380 352 -61 191Z',ink)+
    path('M303 400L443 426 388 424 471 454 366 444 408 459 311 432 341 435 292 414 367 430Z','#c97443')+
    path('M333 327L495 348 445 365 545 387 404 382 473 379 391 353 450 355Z','#ffc878')+
    path('M-34 298L317 431 358 443 236 405 315 438 84 349Z','#fba864')+
    group(move(22,193,20),grain)+
    path('M23 237L145 293 176 299 286 366 131 302 -3 269Z')+
    path('M-49 320L336 460 391 481 387 507 251 465 -32 352Z',hatch)
  const far=path('M562 393L624 350 608 335 644 335 587 277 680 312 717 263 755 249 774 195 1051 50 1058 306 665 449 579 458 624 423Z',deep,9)+
    path('M564 391L631 345 605 330 655 334 608 297 727 293 672 262 792 195 1057 61 1056 221 716 364 661 376 587 435 602 395Z','#784235',7)+
    path('M579 433L648 373 617 391 579 391 691 337 657 369 722 352ZM658 346L609 328 682 334 660 321 727 323 634 362Z','#fdaf5b')+
    path('M644 379L757 322 695 374 783 317 1053 200 1054 219 703 383 641 389Z','#d37a3b')+
    path('M630 428L749 356 988 261 1061 232 1054 285 738 418Z',hatch)+
    group(move(1087,88,-27) + ' scale(-1 1)',grain)+
    path('M746 293L1004 137 853 241 934 209 716 336 804 261ZM849 198L912 140 1022 98 867 194Z')+
    group(move(943,162,-24),oval(0,6,21,15,ink)+oval(0,-1,18,13,'#53728a')+
      path('M-18 1Q-18 -13 1 -13L14 -7 2 -8Z',ice)+line('M-7 -2L9 1',ink,4))
  return near+far
}

function dash(rand) {
  const speed=times(75,()=>{
    const len=170+rand(530)
    return group(move(517,355,rand(360)),
      path('M'+len+' 0L774 -4 782 '+(rand(12)+2)+'Z',rand(3)?ink:ice),.5+rand(50)*.01)
  })
  const shatter=times(28,i=>{
    const angle=i*13+rand(9)
    return group(move(524,387,angle),path('M0 5L'+(57+rand(196))+' '+(rand(28)-8)+' 16 -15Z',i%3?foam:'#ffb954'))
  })
  const chips=times(42,i=>{
    const a=rand(360), dist=86+rand(360)
    return group(move(534+dist*Math.cos(a),385+dist*Math.sin(a),a*57.2958-21+rand(42),.25+rand(105)*.01),
      path('M-33 4L6 -8 4 -5 21 -11 17 1 30 -3 1 8Z',i%3?'#ac5430':deep,3)+
      path('M-33 4L7 -8 3 -4 22 -11 18 -6Z','#ffd486')+path('M-11 6L17 0 11 5Z'))
  })
  return shore(rand)+
    path('M-20 -34L819 -9 1059 114 728 272 662 220 -17 112Z','#2c3b54',14)+
    path('M-34 52L743 187 1058 15V-15H-20Z','#112039',12)+
    path('M136 18L786 114 655 87 941 116 849 178 504 111 777 156Z','#36506a')+
    line('M109 124L726 218 1048 57M384 17L802 83 974 -8M-24 173L556 277',ink,15)+speed+
    splitPlank(rand)+shatter+boot(rand)+chips+
    path('M484 354L517 369 537 322 541 361 567 338 550 376 613 369 549 392 595 472 526 407 491 502 502 420 438 455 489 398 395 397 484 384 420 328Z',foam)+
    line('M511 425L478 513M563 390L676 403M565 414L622 503M596 365L807 276M506 305L246 47',foam,3)+rain(rand,45)
}

const details={strap,wind,chain,dash}
export function detailArt(id) {
  if (!Object.hasOwn(details,id)) return ''
  return defs+'<g stroke-linejoin="round" stroke-linecap="round" filter="url(#tooth)">'+details[id](scatter(369))+'</g>'
}
