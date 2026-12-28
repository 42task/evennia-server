import { skyline } from './skyline.js'

const light = '#00ff00', body = '#00ed00', dim = '#00bf00', line = '#008f00', black = '#000000'
const heart = ['0110110','1111111','1111111','0111110','0011100','0001000']
const hood = ['000111000','001111100','011111110','011000110','110101011','110000011','001111100','011010110','110010011']
const portraits = new Map([
  ['hood', hood],
  ['hat', [
    '00000100000',
    '00001110000',
    '00110101100',
    '11111111111',
    '00100000100',
    '00101010100',
    '00100000100',
    '00011111000',
    '00001010000',
    '00111011100',
    '01100100110'
  ]],
  ['topknot', [
    '00001110000',
    '00001110000',
    '00000100000',
    '00111111100',
    '00110001100',
    '00101010100',
    '00100000100',
    '00011111000',
    '00011011000',
    '00100100100',
    '01000100010'
  ]],
  ['bandana', [
    '00011110000',
    '00111111000',
    '01000000110',
    '01111111101',
    '00100000110',
    '00101010101',
    '00100000101',
    '00011111000',
    '00001110000',
    '00111101100',
    '01101000110'
  ]],
  ['braids', [
    '00011011000',
    '00111111100',
    '01111011110',
    '01110001110',
    '01100000110',
    '01101010110',
    '10100000101',
    '01011111010',
    '11001010011',
    '01010101010',
    '10100100101'
  ]],
  ['plume', [
    '00000000011',
    '00000000111',
    '00011100110',
    '00111111100',
    '11111111110',
    '00100000100',
    '00101010100',
    '00100000100',
    '00011111000',
    '00110001100',
    '00011111000',
    '01100100110'
  ]]
])
const pointer = ['10000','11000','11100','11110','11111','11110','11100','11000','10000']
const speaker = ['00001000','00011010','11111001','11111001','11111001','00011010','00001000']
const clean = text => String(text || '').replace(/[\r\n\t]/g,' ')
export function draw(c, m) {
  function rect(x,y,w,h,color) { c.fillStyle = color; c.fillRect(x,y,w,h) }
  function icon(rows,x,y,color,k=2) {
    rows.forEach((row,j) => {
      for (let i=0; i<row.length; i++) if (row[i]==='1') rect(x+i*k,y+j*k,k,k,color)
    })
  }
  function label(text, x, y, size=22, color=light, width=440, align='left', bold=false) {
    let value = clean(text)
    c.font = (bold?'bold ':'') + size + 'px sans-serif'
    c.textBaseline = 'middle'; c.textAlign = align; c.fillStyle = color
    const length = str => c.measureText?.(str)?.width ?? Array.from(str).length*size
    if (length(value) > width) {
      const chars = Array.from(value).slice(0, 40)
      while (chars.length && length(chars.join('') + '…')>width) chars.pop()
      value = chars.join('') + '…'
    }
    c.fillText(value,x,y)
  }
  const mid = (t,y,n=22,color=light) => label(t,240,y,n,color,440,'center')
  const right = (t,y,n=20,color=dim,width=170) => label(t,461,y,n,color,width,'right')
  function rule(y) { rect(18,y,444,1,line) }
  function hint(text) {
    rule(279)
    mid(m.notice || text,300,20,m.notice ? light : dim)
  }
  function choices(y, count, gap=42, frame=m) {
    const list = frame.options
    const first = Math.min(Math.max(0,frame.pick-count+1), Math.max(0,list.length-count))
    const n = Math.min(list.length,count)
    for(let i=0; i<n; i++) {
      const selected = i+first === frame.pick, cy = y+i*gap
      if (selected) {
        rect(17,cy-19,445,38,'#003200')
        rect(17,cy-19,4,38,light)
        icon(pointer,33,cy-9,light)
      }
      label(list[i+first],55,cy,selected?23:22, selected ? light : body,365,'left',selected)
      if (selected) right((frame.pick+1)+'/'+list.length,cy,20,body,76)
    }
    if (list.length>n) {
      const h = n*gap-5
      rect(468,y-18,2,h,'#005e00')
      rect(468,y-18+Math.floor(h*first/list.length),2,Math.ceil(h*n/list.length),light)
    }
  }
  function title(t,detail) {
    label(t,20,26,26,light,310,'left',true)
    if (detail) right(detail,26)
    rule(51)
  }
  function listening(example) {
    rule(156)
    const live = m.voice === 'listen'
    mid(live ? '正在聆听' : '正在识别',189,25)
    mid(m.heard || (live ? example : '正在等待最后一句话'),236,21,body)
    hint((live ? (m.tapTalk ? '再点发送' : '松开发送')+'    ' : '')+'双击取消')
  }
  rect(0,0,480,320,black)
  if (m.checking && m.panel !== 'account') {
    skyline(c,'cliff',147,47)
    mid('风 暴 海 岸',130,30)
    mid('正在恢复冒险进度',188,22,body)
    hint('轻点以游客身份继续')
    return
  }
  if (m.panel === 'join') {
    const bound=m.account.phase==='bound'
    title('多人世界','风暴海崖')
    label('与网页、小程序玩家在同一世界冒险。',20,83,21,body)
    label(bound?'进入后，同一角色在手机上会下线。':'需要先在微信小程序绑定眼镜。',20,116,21)
    label('单人存档会保留在眼镜上。',20,149,21,dim)
    choices(195,2,44)
    hint('轻点确认    双击返回')
  } else if (m.panel === 'world') {
    const w=m.online, room=w.room
    if (w.mode==='room') {
      // Center the 2× sprites at the original hood's midpoint.
      const portrait = portraits.get(room.avatar) || hood
      icon(portrait,28-portrait[0].length,20-portrait.length,light)
      label(room.name,46,21,20,body,157)
      label(room.hp==null?'生命  —':'生命 '+room.hp+'/'+(room.maxHp||'—'),214,21,20,body,128)
      right(room.weapon||'徒手',21,20,body,108)
      rule(41)
      label(room.place,19,67,26,light,280,'left',true)
      right((w.chat.phase==='ready'?'收听 · ':'')+'同房 '+w.count,67,20,light,208)
      w.lines.forEach((t,i)=>label(t,19,104+i*27,21,body,444))
      if (m.voice!=='idle') return listening('可以说“爬树”或“这里有谁”')
      choices(171,3,42,w)
      hint(w.busy?'正在发送…':'滑动选择   轻点行动   长按说话   双击互动')
    } else if (w.mode==='chat') {
      title('声网语音房',room.place)
      const ch=w.chat
      const state=ch.transmitting?'正在向同房玩家说话':ch.phase==='ready'?'正在收听  ·  已闭麦':
        ch.phase==='joining'?'正在连接…':ch.reason||'加入后默认闭麦'
      mid(state,85,24)
      mid(ch.transmitting?'松开立即闭麦':ch.phase==='ready'?'在此页长按对讲，松开闭麦':'只与当前地点的语音玩家通话',121,21,body)
      mid(ch.enabled?'换地点时自动切换频道':'加入会使用麦克风和网络',151,20,dim)
      choices(196,2,45,w)
      hint(ch.transmitting?'单次对讲最长 20 秒':'游戏指令和房间对讲分开')
    } else if (w.mode==='people' || w.mode==='pages') {
      title(w.title,(w.pick+1)+' / '+w.count)
      w.lines.forEach((t,i)=>label(t,20,80+i*42,21,body,444))
      hint((w.updated?'有新消息    ':'')+'滑动翻页    轻点返回房间')
    } else if (w.mode==='confirm') {
      title(w.title,'房间发言')
      w.lines.forEach((t,i)=>label(t,20,93+i*33,21,body,444))
      choices(187,2,45,w)
      hint('同房玩家可见    双击取消')
    } else if (w.mode==='social'||w.mode==='say') {
      title(w.mode==='social'?'多人互动':'房间发言',room.place)
      if (m.voice!=='idle') {
        mid('识别后可预览，确认后才会发给同房玩家',103,20)
        return listening('说一句话')
      }
      choices(78,5,43,w)
      hint('滑动选择    轻点确认    双击回到房间')
    } else {
      title('多人世界','风暴海崖')
      mid(w.failure||'正在进入风暴海崖…',127)
      if (w.failure) choices(212,1,42,w)
      hint('双击返回单人冒险')
    }
  } else if (m.panel === 'play') {
    icon(hood,19,11,light)
    label(m.name,46,21,20,body,115)
    for (let i=0; i<3; i++) icon(heart,169+i*26,12, i<m.hp ? light : '#005900',3)
    label(m.weapon,262,21,20,body,86)
    if (m.reader) icon(speaker,357,13,dim)
    right(m.steps+' 步',21,20,body,82)
    rule(41)
    label(m.title,18,67,28,light,247,'left',true)
    skyline(c,m.art,274,46)
    m.lines.forEach((t,j) => label(t,19,105+j*27,21,body,444))
    if (m.voice !== 'idle') {
      listening('说出行动，或说“第一个”')
    } else {
      choices(171,3)
      hint('滑动选择   轻点行动   长按说话   双击菜单')
    }
  } else if (m.panel === 'menu') {
    title('风暴海岸',m.name)
    choices(78,5,43)
    hint('滑动选择    轻点确认    双击退出游戏')
  } else if (m.panel === 'journal') {
    title(m.title,(m.pos+1)+' / '+m.count)
    m.lines.forEach((t,i) => label(t,21,80+42*i,21, i===2?light:body))
    hint('滑动翻页    轻点继续冒险')
  } else if (m.panel === 'help') {
    title('操作帮助','风暴海岸')
    ;['滑动听选项，轻点执行。','长按半秒后说话，松开发送。','说“当前目标”“提示”或“第二项”。','无法长按时，在菜单选语音输入。','麦克风和系统朗读可能联网。']
      .forEach((t,i) => label(t,20,80+42*i,22,body))
    hint('轻点继续冒险    双击打开菜单')
  } else if (m.panel === 'confirm') {
    title('重新启程')
    label('从海崖出发，清除这次旅程的进度。',20,96)
    label('已收集的结局会保留。',20,134,22,body)
    choices(193,2,45)
    hint('轻点确认    双击返回菜单')
  } else if (m.panel === 'account') {
    title('微信绑定',m.account.user ? '已绑定' : '风暴海岸')
    mid(m.account.message,84,21,body)
    if (m.account.code) mid(m.account.code.split('').join(' '),153,37)
    else if (m.account.user) mid(m.name,147,28)
    else if (m.options.length>1) mid('在码鸭制造打开「风暴海岸」',119,21)
    choices(m.options.length>1 ? 162 : 230,3,43)
    hint(m.account.code ? '核对数字后在微信确认' : '轻点确认    双击返回')
  }
}
