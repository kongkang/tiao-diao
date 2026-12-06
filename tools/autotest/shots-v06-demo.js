// v0.6.1 新版更新演示视频专用截图脚本（单次 9420 长连接）
// 产出 5 张 367x794 真实界面截图到 tools/update-demo-v06/shots/
const fs = require('fs')
const path = require('path')
const { connectAutomation } = require('./lib/connect-ws.js')
const injectSong = require('./inject-song.js')

const ROOT = path.resolve(__dirname, '../..')
const OUT_DIR = path.join(ROOT, 'tools', 'update-demo-v06', 'shots')
fs.mkdirSync(OUT_DIR, { recursive: true })
const sleep = ms => new Promise(r => setTimeout(r, ms))

async function cleanState(mp) {
  await mp.evaluate(() => {
    require('services/session.js').clear()
    require('services/identity.js').clearProfile()
    require('services/identity.js').lockAdminLocal()
    require('services/ad.js').setSimEnabled(false)
    require('services/billing.js').resetLocalEnt()
    require('services/history.js').clear()
    wx.getStorageInfoSync().keys.forEach(k => {
      if (k.indexOf('ad_fail_grant_') === 0) wx.removeStorageSync(k)
    })
  })
}

async function main() {
  const mp = await connectAutomation({ start: true, project: ROOT })
  const errors = []
  mp.on('exception', err => errors.push(err && err.message ? err.message : String(err)))

  await mp.reLaunch('/pages/index/index')
  await sleep(1500)
  await cleanState(mp)

  // 1. 新版轻国风首页（带经典戏曲历史记录）
  await mp.evaluate(() => {
    require('services/ad.js').setSimEnabled(false)
    require('services/billing.js').writeLocalEnt({ free: false, monthly: false, minutes: 0 })
    require('services/history.js').add({ name: '苏三起解（伴奏）.mp3', semitones: 2, durationSec: 213, fileName: 'a.mp3' })
    require('services/history.js').add({ name: '贵妃醉酒 伴奏.wav', semitones: -1, durationSec: 168, fileName: 'b.wav' })
  })
  await mp.reLaunch('/pages/index/index')
  await sleep(1600)
  let page = await mp.currentPage()
  await page.setData({ entitlement: null })
  await sleep(400)
  await mp.screenshot({ path: path.join(OUT_DIR, 'demo-01-index.png') })
  console.log('✓ demo-01-index.png')

  // 2. 贴链接 30 分钟长视频选段页
  await mp.reLaunch('/pages/link/index')
  await sleep(1200)
  page = await mp.currentPage()
  await page.setData({
    urlText: 'https://www.bilibili.com/video/BV1xx411c7mD',
    parsed: {
      ref: { platform: 'bilibili', cid: 1 },
      platformName: 'B站',
      title: '经典京剧名段伴奏合集（全本 90 分钟）',
      cover: '',
      durationSec: 5400,
      durationText: '1 小时 30 分',
    },
    slice: {
      startMin: 15,
      maxStartMin: 60,
      fromMin: 16,
      maxMin: 30,
      takenText: '30 分 0 秒',
    },
  })
  await sleep(600)
  await mp.screenshot({ path: path.join(OUT_DIR, 'demo-02-link.png') })
  console.log('✓ demo-02-link.png')

  // 3. 新版国风变调页（默认原调 0，展示 30 分钟截取信息）
  await injectSong(mp, 5, '经典京剧名段伴奏（30分钟）.mp3')
  await mp.evaluate(() => {
    require('services/session.js').setSemitones(0)
  })
  await mp.reLaunch('/pages/pitch/index')
  await sleep(1800)
  page = await mp.currentPage()
  await page.setData({
    song: { name: '经典京剧名段伴奏（30分钟）.mp3', channels: 2 },
    durationText: '30 分钟',
    durationFloor: 1800,
    playTotalText: '30:00',
    sliceText: '已截取第 16 ~ 46 分钟（30 分钟）',
    semitones: 0,
    semitonesDisplay: '0',
    pitchLabel: '原调',
    verifyState: 'ok',
  })
  await sleep(500)
  await mp.screenshot({ path: path.join(OUT_DIR, 'demo-03-pitch.png') })
  console.log('✓ demo-03-pitch.png')

  // 4. 解锁页（30 分钟长曲目，看 1 个视频即可下载）
  await mp.evaluate(() => {
    const session = require('services/session.js')
    const song = session.getSong()
    if (song) {
      song.name = '经典京剧名段伴奏（30分钟）.mp3'
      song.durationSec = 1800
      song.verified = true
      session.setSong(song)
    }
    session.setSemitones(2)
    require('services/ad.js').setSimEnabled(true)
    require('services/billing.js').writeLocalEnt({ free: false, monthly: false, minutes: 0 })
  })
  await mp.reLaunch('/pages/unlock/index')
  await sleep(2000)
  page = await mp.currentPage()
  const unlockData = await page.data()
  if (unlockData.selected !== 'free') {
    await page.callMethod('onPick', { currentTarget: { dataset: { v: 'free' } } })
    await sleep(300)
  }
  await page.setData({
    adMode: true,
    selected: 'free',
    confirmText: '看视频下载',
    'entitlement.free': false,
    'entitlement.monthly': false,
    'entitlement.minutes': 0,
  })
  await sleep(400)
  const finalUnlock = await page.data()
  console.log('unlock state:', JSON.stringify({
    selected: finalUnlock.selected,
    adMode: finalUnlock.adMode,
    minutes: finalUnlock.billing && finalUnlock.billing.minutes,
    adCount: finalUnlock.billing && finalUnlock.billing.adCount,
    confirmText: finalUnlock.confirmText,
  }))
  await mp.screenshot({ path: path.join(OUT_DIR, 'demo-04-unlock-ad1.png') })
  console.log('✓ demo-04-unlock-ad1.png')

  // 5. 新版完成页
  await mp.evaluate(() => {
    require('services/session.js').setLastResult({
      path: '',
      fileName: '【音乐转调-升2半音】经典京剧名段伴奏.mp3',
      name: '经典京剧名段伴奏.mp3',
      semitones: 2,
      bytes: 28600000,
    })
  })
  await mp.reLaunch('/pages/result/index')
  await sleep(1200)
  await mp.screenshot({ path: path.join(OUT_DIR, 'demo-05-result.png') })
  console.log('✓ demo-05-result.png')

  // 收尾清理
  await cleanState(mp)
  await mp.reLaunch('/pages/index/index')
  await sleep(800)
  await mp.disconnect()

  console.log('JS_ERRORS:', JSON.stringify(errors))
  if (errors.length) process.exit(1)
}

main().catch(e => {
  console.error('FATAL:', e && e.stack ? e.stack : e)
  process.exit(1)
})
