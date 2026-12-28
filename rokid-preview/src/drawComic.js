import {loadScenes,printTexture} from './comicArt.js'

// Artwork is lettered at the same resolution for reading and export.
// The only persistent source for custom text is the player's existing chapter.
const width=1024
const ink='#090f1c', paper='#fff1d4', flame='#ff7439'
const display='"STXingkai","Xingkai SC","Kaiti SC","STKaiti","Songti SC",serif'
const serif='"Songti SC","STSong","Noto Serif CJK SC",serif'
const body='"Kaiti SC","STKaiti","PingFang SC","Microsoft YaHei",sans-serif'
const font=(size,family=body,weight=600)=>weight+' '+size+'px '+family
const segmenter=typeof Intl.Segmenter==='function' && new Intl.Segmenter('zh',{granularity:'grapheme'})

function wrap(ctx,txt,max) {
  const lines=[]
  for (const para of txt.trim().split(/\n+/)) {
    const glyphs=segmenter?Array.from(segmenter.segment(para),s=>s.segment):Array.from(para)
    let line=''
    for (const g of glyphs) {
      if (line && ctx.measureText(line+g).width>max && !/^[，。！？：、；」』”）…]/.test(g)) {
        if (/[「『“（]$/.test(line)) {
          lines.push(line.slice(0,-1))
          line=line.slice(-1)
        } else {lines.push(line);line=''}
      }
      line+=g
    }
    if (line) lines.push(line)
  }
  return lines
}
function letter(ctx,text,x,y,face,color=paper,align='left',max=930) {
  ctx.font=face
  ctx.textAlign=align
  ctx.textBaseline='middle'
  ctx.fillStyle=color
  ctx.fillText(text,x,y,max)
}

function header(ctx,title,label) {
  const wash=ctx.createLinearGradient(0,0,0,318)
  wash.addColorStop(0,'#172539')
  wash.addColorStop(1,ink)
  ctx.fillStyle=wash
  ctx.fillRect(0,0,width,318)
  ctx.save()
  ctx.translate(500,125)
  ctx.rotate(-.042)
  for (const [i,char] of Array.from('风暴海岸').entries()) {
    letter(ctx,char,[-245,-80,78,238][i],[5,-3,8,-4][i],font([182,172,174,181][i],display),paper,'center')
  }
  ctx.fillStyle='#db4a29'
  ctx.fillRect(352,-40,48,105)
  letter(ctx,'听',376,-12,font(35,serif,800),paper,'center')
  letter(ctx,'潮',376,36,font(35,serif,800),paper,'center')
  ctx.restore()
  const titleSize=title.length>24?34:42
  ctx.font=font(titleSize,serif)
  const lines=wrap(ctx,title,710)
  const total=lines.length*55
  const stampX=(width-Math.min(714,Math.max(...lines.map(line=>ctx.measureText(line).width)))-164)/2
  letter(ctx,label,stampX,263,font(36,serif,700),'#ffa163')
  ctx.fillStyle=flame
  ctx.fillRect(stampX+130,244,3,36)
  lines.forEach((line,i)=>letter(ctx,line,stampX+164,263+i*55,font(titleSize,serif),paper,'left',720))
  return total+265
}

function prepare(ctx,frame,assets,special,n) {
  const {art}=frame
  const source=assets.get(art)
  const inset=special ? ({chain:50,inn:43,tea:92,sword:42,strap:24}[art] || 0) : n%3===1?36:0
  const w=width-2*inset
  const h=source?Math.round(w*source[4]/source[3]):0
  const dialogue=Boolean(frame.speech)
  let balloon=frame.speech
  let caption=frame.caption
  // A short spoken line at the end of a paragraph can go inside the art.
  // Never invent dialogue for the player's version or print it twice.
  if (source && art==='keeper' && !special) {
    const quote=caption.trim().match(/[「“][^「」“”\n]{1,11}[」”]$/)
    if (quote) {
      ctx.font=font(42)
      balloon=wrap(ctx,quote[0],290)
      caption=caption.trim().slice(0,quote.index)
    }
  }
  const size=dialogue?60:special?45:43
  const face=font(size,dialogue?display:body,dialogue?600:500)
  ctx.font=face
  const lines=wrap(ctx,caption,847)
  const lineH=Math.round(size*1.42)
  const copyH=lines.length*lineH
  const gap=source?special?38:30:48
  const blockH=copyH+(lines.length?gap*2:gap)
  return {...frame,balloon,source,h,w,inset,lines,face,lineH,blockH,
    height:h+blockH+(frame.after?260:0)}
}

function sfx(ctx,word,x,y,angle) {
  ctx.save()
  ctx.translate(x,y)
  ctx.rotate(angle)
  ctx.font=font(111,display,700)
  ctx.lineJoin='round'
  ctx.lineWidth=13
  ctx.textAlign='center'
  ctx.textBaseline='middle'
  ctx.strokeStyle=ink
  ctx.strokeText(word,0,0)
  ctx.fillStyle=paper
  ctx.fillText(word,0,0)
  ctx.restore()
}
function speech(ctx,x,y,lines) {
  ctx.save()
  ctx.translate(x,y)
  ctx.fillStyle=paper
  ctx.strokeStyle=ink
  ctx.lineWidth=5
  ctx.beginPath()
  ctx.moveTo(154,53)
  ctx.lineTo(235,84)
  ctx.lineTo(180,22)
  ctx.bezierCurveTo(219,-122,-193,-135,-196,-5)
  ctx.bezierCurveTo(-197,99,84,112,154,53)
  ctx.closePath()
  ctx.fill();ctx.stroke()
  lines.forEach((line,i)=>letter(ctx,line,-7,-5+55*(i-(lines.length-1)/2),font(42),ink,'center',334))
  ctx.restore()
}

function panel(ctx,p,y,n,special) {
  const {art,h,w,inset,source,lines,face,lineH,blockH}=p
  if (source) {
    ctx.drawImage(...source,inset,y,w,h)
    if (source[4]===512) printTexture(ctx,inset,y,w,h)
    if (inset) {
      ctx.strokeStyle='#ffdf9d95';ctx.lineWidth=2
      ctx.strokeRect(inset+1,y+1,w-2,h-2)
    }
    const sound=p.effect || ({dash:'咔嚓',strap:'咔哒',battle:'铛'}[art])
    if (sound) sfx(ctx,sound,art==='dash'?808:203,y+h*.72,-.23)
    if (p.balloon) speech(ctx,240+inset,y+115,p.balloon)
  }
  const baseline=y+h
  const start=baseline+(blockH-(lines.length-1)*lineH)/2
  if (special) {
    lines.forEach((line,i)=>letter(ctx,p.speech?'“'+line+'”':line,width/2,start+i*lineH,face,
      p.speech?'#ffc278':paper,'center',935))
  } else if (lines.length) {
    ctx.fillStyle=source?flame:'#5d92ac'
    ctx.fillRect(48,start-20,5,(lines.length-1)*lineH+39)
    lines.forEach((line,i)=>letter(ctx,line,81,start+i*lineH,face,paper,'left',906))
  }
  if (p.after) p.after.split('\n').forEach((line,i)=>
    letter(ctx,line,width/2,baseline+blockH+84+82*i,font(50,serif),i?'#89cce2':paper,'center'))
}

function exportPart(batch,headerH,title,label,special,last) {
  const canvas=document.createElement('canvas')
  canvas.width=width
  canvas.height=headerH+batch.reduce((sum,p)=>sum+p.height,0)+(last?144:0)
  const ctx=canvas.getContext('2d',{alpha:false})
  ctx.fillStyle=ink
  ctx.fillRect(0,0,width,canvas.height)
  ctx.imageSmoothingQuality='high'
  if (headerH) header(ctx,title,label)
  let y=headerH
  batch.forEach((p,i)=>{panel(ctx,p,y,i,special);y+=p.height})
  if (last) {
    ctx.fillStyle='#ae7954'
    ctx.fillRect(250,y+67,130,2)
    ctx.fillRect(644,y+67,130,2)
    letter(ctx,label+'  完',512,y+67,font(34,serif),'#e6b486','center')
  }
  return new Promise((resolve,reject)=>canvas.toBlob(blob=>{
    canvas.width=canvas.height=1
    if (!blob) return reject(Error('长图生成失败'))
    const description=[headerH?label+' '+title:'',...batch.flatMap(p=>[...(p.speech||[]),p.caption,p.after])].filter(Boolean).join('\n')
    resolve({blob,description})
  },'image/jpeg',.945))
}

export async function drawComic({title,label,frames,special=false}) {
  if (!frames.length) throw Error('没有正文')
  const assets=await loadScenes(frames)
  const measure=document.createElement('canvas').getContext('2d')
  let headerH=header(measure,title,label), height=headerH
  const output=[]
  let batch=[]
  for (const [i,frame] of frames.entries()) {
    const p=prepare(measure,frame,assets,special,i)
    if (height+p.height>11000 && batch.length) {
      output.push(await exportPart(batch,headerH,title,label,special,false))
      headerH=height=0
      batch=[]
    }
    batch.push(p)
    height+=p.height
  }
  output.push(await exportPart(batch,headerH,title,label,special,true))
  return output
}
