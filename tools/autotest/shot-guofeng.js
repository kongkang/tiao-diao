// 一次性全站国风 UI 截图验收 + 核心尺寸/报错自检（走 9420 长连接）
const fs = require('fs')
const path = require('path')
const { connectAutomation } = require('./lib/connect-ws.js')
const injectSong = require('./inject-song.js')

const ROOT = path.resolve(__dirname, '../..')
const OUT_DIR = process.argv[2] || path.join(__dirname, 'shots', 'guofeng')
fs.mkdirSync(OUT_DIR, { recursive: true })
const sleep = ms => new Promise(r => setTimeout(r, ms))

async function main() {
  const mp = await connectAutomation({ start: true, project: ROOT })
  const errors = []
  mp.on('exception', err => errors.push(err && err.message ? err.message : String(err)))

  // 先切到首页确保 AppService 模块上下文已就绪
  await mp.reLaunch('/pages/index/index')
  await sleep(1500)

  // 1. 首页（默认态 + 历史态）
  await mp.evaluate(() => {
    require('services/session.js').clear()
    require('services/identity.js').clearProfile()
    require('services/identity.js').lockAdminLocal()
    require('services/ad.js').setSimEnabled(false)
    require('services/billing.js').resetLocalEnt()
    require('services/history.js').clear()
    require('services/history.js').add({ name: '苏三起解（伴奏）.mp3', semitones: 2, durationSec: 213, fileName: 'a.mp3' })
    require('services/history.js').add({ name: '贵妃醉酒 伴奏.wav', semitones: -1, durationSec: 168, fileName: 'b.wav' })
  })
  await mp.reLaunch('/pages/index/index')
  await sleep(1500)
  await mp.screenshot({ path: path.join(OUT_DIR, '01-index.png') })

  // 2. 贴链接页（含长视频 30 分钟选段态）
  await mp.reLaunch('/pages/link/index')
  await sleep(1200)
  let page = await mp.currentPage()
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
  await sleep(500)
  await mp.screenshot({ path: path.join(OUT_DIR, '02-link.png') })

  // 3. 变调页（注入测试音频，量 .play-btn 尺寸防止扁椭圆）
  await injectSong(mp, 5)
  await mp.reLaunch('/pages/pitch/index')
  await sleep(1800)
  page = await mp.currentPage()
  const playBtn = await page.$('.play-btn')
  const playSize = playBtn ? await playBtn.size() : null
  await mp.screenshot({ path: path.join(OUT_DIR, '03-pitch.png') })

  // 4. 解锁页（广告演示开启态，验证"看 1 个视频"文案 + 三档选中态）
  await mp.evaluate(() => {
    require('services/ad.js').setSimEnabled(true)
    require('services/billing.js').writeLocalEnt({ free: false, monthly: false, minutes: 23 })
  })
  await mp.reLaunch('/pages/unlock/index')
  await sleep(1500)
  await mp.screenshot({ path: path.join(OUT_DIR, '04-unlock-ad1.png') })

  // 5. 买分钟页
  await mp.reLaunch('/pages/buy/index?pick=pkg_60')
  await sleep(1200)
  await mp.screenshot({ path: path.join(OUT_DIR, '05-buy.png') })

  // 6. 我的页（已登录 + 余额 + 历史 + 测头像圆框/角标）
  const avatarPath = await mp.evaluate(() => {
    const p = wx.env.USER_DATA_PATH + '/test-avatar.png'
    const b64 = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=='
    wx.getFileSystemManager().writeFileSync(p, b64, 'base64')
    return p
  })
  await mp.reLaunch('/pages/me/index')
  await sleep(1200)
  page = await mp.currentPage()
  await page.callMethod('onChooseAvatar', { detail: { avatarUrl: avatarPath } })
  await sleep(600)
  await page.callMethod('onNickInput', { detail: { value: '老票友' } })
  await page.callMethod('onSaveName')
  await sleep(500)
  const avatarWrap = await page.$('.avatar-wrap')
  const avatarSize = avatarWrap ? await avatarWrap.size() : null
  await mp.screenshot({ path: path.join(OUT_DIR, '06-me.png') })

  // 7. 结果页（模拟结果态预览）
  await mp.evaluate(() => {
    require('services/session.js').setLastResult({
      path: '',
      fileName: '【音乐转调-升2半音】苏三起解.mp3',
      name: '苏三起解.mp3',
      semitones: 2,
      bytes: 3400000,
    })
  })
  await mp.reLaunch('/pages/result/index')
  await sleep(1200)
  await mp.screenshot({ path: path.join(OUT_DIR, '07-result.png') })

  // 收尾清理
  await mp.evaluate(() => {
    require('services/session.js').clear()
    require('services/identity.js').clearProfile()
    require('services/identity.js').lockAdminLocal()
    require('services/ad.js').setSimEnabled(false)
    require('services/billing.js').resetLocalEnt()
    require('services/history.js').clear()
  })
  await mp.reLaunch('/pages/index/index')
  await sleep(800)
  await mp.disconnect()

  console.log('SHOTS_DIR:', OUT_DIR)
  console.log('PLAY_BTN_SIZE:', JSON.stringify(playSize))
  console.log('AVATAR_WRAP_SIZE:', JSON.stringify(avatarSize))
  console.log('JS_ERRORS:', JSON.stringify(errors))
  if (errors.length) process.exit(1)
}

main().catch(e => {
  console.error('FATAL:', e.message)
  process.exit(1)
})
