const { test } = require('node:test');
const assert = require('node:assert/strict');
const handler = require('../api/contact.js');

const valid = { name: 'Audit example', email: 'audit@example.com', message: 'A safe mocked enquiry.' };
function response() {
  return {
    headers: {}, code: null, body: null,
    setHeader(name, value) { this.headers[name] = value; },
    status(code) { this.code = code; return this; },
    json(body) { this.body = body; return this; },
  };
}

test('invalid requests never contact the provider', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => { throw new Error('Unexpected provider call'); });
  const get = response();
  await handler({ method: 'GET' }, get);
  assert.equal(get.code, 405);
  assert.equal(get.headers.Allow, 'POST');
  for (const body of [null, [], 'invalid', {}, { ...valid, name: {} }, { ...valid, message: 123 },
    { ...valid, selectedItem: {} }, { ...valid, email: 'a@@example.com' }, { ...valid, name: ' ' },
    { ...valid, name: 'name\r\nBcc: injected@example.com' }, { ...valid, message: 'x'.repeat(10001) }]) {
    const res = response();
    await handler({ method: 'POST', body }, res);
    assert.equal(res.code, 400);
    assert.equal(res.headers['Cache-Control'], 'no-store');
  }
  assert.equal(fetch.mock.callCount(), 0);
});

test('provider success and failures are bounded and handled without leaking provider details', async t => {
  const previous = process.env.RESEND_API_KEY;
  try {
    delete process.env.RESEND_API_KEY;
    let res = response();
    await handler({ method: 'POST', body: valid }, res);
    assert.equal(res.code, 503);
    process.env.RESEND_API_KEY = 'audit-dummy-key';
    for (const result of [
      async () => { throw new Error('private upstream diagnostic'); },
      async () => ({ ok: false }),
      async () => ({ ok: true, json: async () => { throw new SyntaxError('non-JSON response'); } }),
      async () => ({ ok: true, json: async () => ({}) }),
      async () => { throw new DOMException('Timed out', 'TimeoutError'); },
    ]) {
      t.mock.method(globalThis, 'fetch', result);
      res = response();
      await handler({ method: 'POST', body: valid }, res);
      assert.equal(res.code, 502);
      assert.equal(res.body.error.includes('private'), false);
      t.mock.restoreAll();
    }
    let payload;
    t.mock.method(globalThis, 'fetch', async (url, options) => {
      assert.equal(url, 'https://api.resend.com/emails');
      assert.ok(options.signal instanceof AbortSignal);
      payload = JSON.parse(options.body);
      return { ok: true, json: async () => ({ id: 'mock-message-id' }) };
    });
    res = response();
    await handler({ method: 'POST', body: { ...valid, name: '<b>Example</b>', message: '<script>example</script>\nSecond line' } }, res);
    assert.equal(res.code, 200);
    assert.deepEqual(res.body, { ok: true, id: 'mock-message-id' });
    assert.ok(payload.html.includes('&lt;b&gt;Example&lt;/b&gt;'));
    assert.ok(payload.html.includes('&lt;script&gt;example&lt;/script&gt;<br>Second line'));
    assert.equal(payload.html.includes('<script>'), false);
    assert.equal(payload.reply_to, valid.email);
  } finally {
    if (previous === undefined) delete process.env.RESEND_API_KEY;
    else process.env.RESEND_API_KEY = previous;
  }
});
