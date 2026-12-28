import {coastArt,heroDefs} from './coastArt.js'
import {detailArt} from './detailArt.js'
import {innArt} from './innArt.js'

// Only fixed scene identifiers ever enter the SVG. The user's prose is drawn
// separately with fillText, so it doesn't become markup, a URL or script.
const print=['keeper','tea','sword']
export async function sceneMarkup(id) {
  if (id==='interlude' || print.includes(id)) return ''
  const scene=coastArt(id) || detailArt(id) || innArt(id) || (await import('./cryptArt.js')).cryptArt(id)
  if (!scene) throw Error('缺少画面 '+id)
  return '<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="512" viewBox="0 0 1024 512" stroke-linejoin="round"><defs>'+
    heroDefs+'</defs>'+scene+'</svg>'
}

async function decode(src) {
  const img=new Image()
  img.src=src
  await img.decode()
  return img
}
export async function loadScenes(frames) {
  const ids=new Set(frames.map(f=>f.art))
  ids.delete('interlude')
  const scenes=new Map()
  const requests=[]
  if (print.some(id=>ids.has(id))) {
    requests.push(decode('/comic/innkeeper.webp').then(img=>{
      print.forEach((id,index)=>{
        const top=[0,515,1030][index]
        scenes.set(id,[img,0,top,1024,[506,505,506][index]])
      })
    }))
  }
  for (const id of ids) {
    if (print.includes(id)) continue
    requests.push(sceneMarkup(id).then(async source=>{
      const url=URL.createObjectURL(new Blob([source],{type:'image/svg+xml'}))
      try {scenes.set(id,[await decode(url),0,0,1024,512])}
      finally {URL.revokeObjectURL(url)}
    }))
  }
  await Promise.all(requests)
  return scenes
}

// Deterministic, tiled ink grain unifies the storm scenes at screen and print sizes.
let grain
export function printTexture(ctx,x,y,w,h) {
  if (!grain) {
    grain=document.createElement('canvas')
    grain.width=grain.height=256
    const target=grain.getContext('2d'), pixels=target.createImageData(256,256)
    let seed=23
    for (let i=0;i<pixels.data.length;i+=4) {
      seed=(Math.imul(seed,1664525)+1013904223)>>>0
      pixels.data[i]=pixels.data[i+1]=pixels.data[i+2]=seed>>>24
      pixels.data[i+3]=255
    }
    target.putImageData(pixels,0,0)
  }
  ctx.save()
  ctx.globalAlpha=.22
  ctx.globalCompositeOperation='overlay'
  ctx.fillStyle=ctx.createPattern(grain,'repeat')
  ctx.fillRect(x,y,w,h)
  ctx.restore()
}
