#!/usr/bin/env node
/**
 * 计费、30 分钟链接导入上限与云端预算单元测试（无需微信开发者工具）
 */
const assert = require('assert')
const fs = require('fs')
const path = require('path')

const ROOT = path.resolve(__dirname, '../..')
const noop = () => {}
global.wx = new Proxy({ env: { USER_DATA_PATH: '/tmp' } }, { get: (t, k) => (k in t ? t[k] : noop) })

const config = require(path.join(ROOT, 'miniprogram/config.js'))
const billing = require(path.join(ROOT, 'miniprogram/services/billing.js'))
const quality = require(path.join(ROOT, 'miniprogram/services/quality.js'))

let pass = 0
function check(name, fn) {
  fn()
  pass++
  console.log('  ✓ ' + name)
}

check('config.IMPORT_MAX_SEC === 1800 (30 分钟)', () => {
  assert.strictEqual(config.IMPORT_MAX_SEC, 1800)
})

check('config.AD_MAX_COUNT === 1 (广告封顶 1 个)', () => {
  assert.strictEqual(config.AD_MAX_COUNT, 1)
})

check('billing.calcBilling 对任意时长 adCount 均为 1，分钟与金额规则不变', () => {
  const cases = [
    { sec: 30, min: 1, fen: 10 },
    { sec: 180, min: 3, fen: 30 },
    { sec: 600, min: 10, fen: 100 },
    { sec: 1800, min: 30, fen: 300 },
    { sec: 3600, min: 60, fen: 600 },
  ]
  for (const c of cases) {
    const b = billing.calcBilling(c.sec)
    assert.strictEqual(b.adCount, 1, 'sec=' + c.sec + ' adCount')
    assert.strictEqual(b.minutes, c.min, 'sec=' + c.sec + ' minutes')
    assert.strictEqual(b.priceFen, c.fen, 'sec=' + c.sec + ' priceFen')
  }
})

check('quality.pickKbps(1800, 2, 44100) 返回 160kbps 且未超 95MB', () => {
  const q = quality.pickKbps(1800, 2, 44100)
  assert.strictEqual(q.kbps, 160)
  assert.strictEqual(q.impossible, false)
  assert.ok(q.estimatedBytes < 95 * 1024 * 1024)
})

check('fetchMedia 源码 CALL_WALL_MS >= 10000 且 HARD_MAX_SEC/DEFAULT_MAX_SEC === 1800', () => {
  const src = fs.readFileSync(path.join(ROOT, 'cloudfunctions/fetchMedia/index.js'), 'utf8')
  const wallMatch = src.match(/FETCH_WALL_MS\s*\|\|\s*'(\d+)'/)
  const defaultMatch = src.match(/const\s+DEFAULT_MAX_SEC\s*=\s*(\d+)/)
  const hardMatch = src.match(/const\s+HARD_MAX_SEC\s*=\s*(\d+)/)
  assert.ok(wallMatch && Number(wallMatch[1]) >= 10000, 'CALL_WALL_MS default')
  assert.strictEqual(Number(defaultMatch && defaultMatch[1]), 1800)
  assert.strictEqual(Number(hardMatch && hardMatch[1]), 1800)
})

console.log('\n全部通过：' + pass + ' 项')
