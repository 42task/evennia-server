// Offline import from the owner's Stormcoast checkout (74c5924). Ordinary
// builds use the checked-in Ogg files and never need the originals or FFmpeg.
import {execFileSync,spawnSync} from 'node:child_process'
import {mkdirSync, readFileSync, writeFileSync} from 'node:fs'
import {join} from 'node:path'
import {tracks} from '../app/score.js'
import {effects} from '../app/foley.js'

if (!process.argv[2]) throw Error('Usage: node tools/prepare-sound.mjs /path/to/Stormcoast')
const source=join(process.argv[2],'StormCoast/Assets/Resources')
const output=new URL('../app/assets/sound/',import.meta.url)
const rate=48000, overlap=15360
// [start, period] in original 48 kHz samples. Pairs of similar passages
// matched by spectral rhythm, then aligned by waveform within +/- 15 ms.
const loops={
  '01A':[600000,715536], '01B':[1081920,822904],
  '02A':[2435040,1135712], '02B':[1559040,876428],
  '03A':[2016480,837460], '03B':[818400,1256884],
  '04A':[2092320,1177172], '04B':[2306880,1056192],
  '05A':[71040,742860], '05B':[1142400,734988],
  '06A':[648960,1140240], '06B':[1934880,813608],
  '07A':[1663200,823732], '07B':[155040,881812],
  '08A':[277440,962608], '08B':[654240,792388],
  '09A':[4468800,687076], '09B':[5978400,850400],
  '10A':[1633920,709004], '10B':[632640,720128],
  '11A':[1333920,694528], '11B':[2619360,1229760],
}
const raw=['-f','f32le','-ar',String(rate),'-ac','1']
const encoder=process.env.FFMPEG || 'ffmpeg'
function ffmpeg(args,input) {
  return execFileSync(encoder,['-nostdin','-v','error','-xerror',...args],
    {input,maxBuffer:32*1024*1024})
}
// The original stereo masters are matched, but their shorter mono excerpts
// differ by up to 6 LU. Use one linear gain per excerpt to preserve dynamics.
function matchLevel(samples) {
  const {stderr,status}=spawnSync(encoder,['-nostdin','-hide_banner','-nostats',...raw,'-i','-',
    '-af','ebur128=peak=true:framelog=verbose','-f','null','-'],{input:samples,encoding:'utf8'})
  if (status!==0) throw Error(stderr)
  const integrated=Number(stderr.match(/I:\s+([-\d.]+) LUFS/)[1])
  const peak=Number(stderr.match(/Peak:\s+([-\d.]+) dBFS/)[1])
  return 'volume='+Math.min(-19-integrated,-2.5-peak).toFixed(1)+'dB'
}
function segment(name,music) {
  const file=join(source,music?'TavernScore/'+name+'.flac':'BoardSounds/'+name+'.wav')
  if (!music) return ffmpeg(['-i',file,...raw,'-'])
  const header=readFileSync(file).subarray(0,26)
  if (header.toString('ascii',0,4)!=='fLaC' || header.readUIntBE(18,3)>>>4!==rate)
    throw Error('Expected a 48 kHz FLAC for '+name)
  const total=header.readUIntBE(21,5)%2**36
  const ending=name.startsWith('End')
  const [start,length]=ending ? [total-21*rate,21*rate] : loops[name]
  const stop=start+length+(ending?0:overlap)
  const filters=['atrim=start_sample='+start+':end_sample='+stop,'asetpts=PTS-STARTPTS']
  if (ending) filters.push('afade=t=in:d=1.2:curve=hsin')
  const samples=ffmpeg(['-i',file,'-af',filters.join(','),...raw,'-'])
  if (samples.length!==(stop-start)*4) throw Error('Unexpected source length for '+name)
  if (ending) return samples
  // The last 320 ms overlap the first 320 ms. At the loop point the next
  // sample comes from the continuation of the tail, without a repeated beat.
  for (let i=0;i<overlap;i++) {
    const w=(1-Math.cos(Math.PI*i/(overlap-1)))/2
    samples.writeFloatLE(samples.readFloatLE((i+length)*4)*(1-w)+samples.readFloatLE(i*4)*w,i*4)
  }
  return samples.subarray(0,length*4)
}
const assets=new Map()
let bytes=0
for (const name of [...tracks,...effects]) {
  const music=tracks.includes(name)
  const samples=segment(name,music)
  const filters=music ? [matchLevel(samples)] : []
  if (music && !name.startsWith('End')) {
    filters.push('afade=t=in:ns=288:curve=hsin','afade=t=out:ss='+(samples.length/4-288)+':ns=287:curve=hsin')
  }
  const encoded=ffmpeg([...raw,'-i','-',...(filters.length?['-af',filters.join(',')]:[]),
    '-map_metadata','-1','-c:a','libopus','-application','audio','-b:a',music?'28k':'24k',
    '-vbr','constrained','-fflags','+bitexact','-flags:a','+bitexact','-f','ogg','-'],samples)
  const decoded=ffmpeg(['-i','-',...raw,'-'],encoded)
  if (decoded.length!==samples.length) throw Error('Duration changed for '+name)
  let peak=0
  for (let i=0;i<decoded.length;i+=4) peak=Math.max(peak,Math.abs(decoded.readFloatLE(i)))
  if (!(peak>0 && peak<1)) throw Error('Check decoded peak for '+name+': '+peak)
  assets.set(name,encoded)
  bytes+=encoded.length
  console.log(name,(samples.length/4/rate).toFixed(3)+'s',encoded.length+'B',(20*Math.log10(peak)).toFixed(1)+'dBFS')
}
mkdirSync(output,{recursive:true})
for (const [name,data] of assets) writeFileSync(new URL(name+'.ogg',output),data)
console.log(assets.size+' clips, '+bytes+' bytes')
