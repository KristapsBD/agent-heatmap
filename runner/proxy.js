// The only way out of the test network: tunnels to the hosts in ALLOW, refuses everything else.
const http = require('http');
const net = require('net');
const allow = new Set(process.env.ALLOW.split(','));
const log = (verdict, host) => console.log(new Date().toISOString(), verdict, host);
http
  .createServer((req, res) => {
    log('refused', req.url);
    res.writeHead(403).end('Not allowed in this test\n');
  })
  .on('connect', (req, socket, head) => {
    const [host, port] = req.url.split(':');
    socket.on('error', () => {});
    if (!allow.has(host) || port !== '443') {
      log('refused', req.url);
      socket.end('HTTP/1.1 403 Forbidden\r\n\r\n');
      return;
    }
    log('allowed', host);
    const out = net.connect(443, host, () => {
      socket.write('HTTP/1.1 200 OK\r\n\r\n');
      out.write(head);
      out.pipe(socket);
      socket.pipe(out);
    });
    out.on('error', () => socket.destroy());
    socket.on('close', () => out.destroy());
  })
  .listen(3128);
