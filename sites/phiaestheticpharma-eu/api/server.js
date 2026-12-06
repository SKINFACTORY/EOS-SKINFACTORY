// Contact API for phiaestheticpharma.eu: validates, stores on disk, emails via SMTP.
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import nodemailer from 'nodemailer';

const PORT = Number(process.env.PORT || 3000);
const DATA_DIR = process.env.DATA_DIR || '/data';
const MAIL_TO = process.env.MAIL_TO || 'info@phiaestheticpharma.eu';
const MAIL_FROM = process.env.MAIL_FROM || process.env.SMTP_USER || 'info@phiaestheticpharma.eu';
const { SMTP_HOST, SMTP_USER, SMTP_PASS } = process.env;
const SMTP_PORT = Number(process.env.SMTP_PORT || 587);

fs.mkdirSync(DATA_DIR, { recursive: true });
const LOG = path.join(DATA_DIR, 'messages.jsonl');

// Contador de visitas reales. Punto de partida: histórico de la web en Base44.
const VISITS_FILE = path.join(DATA_DIR, 'visits.json');
const VISITS_BASE = Number(process.env.VISITS_BASE || 98500);
let visits = VISITS_BASE;
try {
  visits = Math.max(VISITS_BASE, Number(JSON.parse(fs.readFileSync(VISITS_FILE, 'utf8')).total) || 0);
} catch {
  /* primer arranque */
}
const saveVisits = () => fs.writeFileSync(VISITS_FILE, JSON.stringify({ total: visits }));
saveVisits();
const BOT = /bot|crawl|spider|slurp|facebookexternalhit|preview|monitor|curl|wget|python|headless/i;
let seenDay = '';
const seen = new Set(); // visitantes únicos por día (hash de ip+navegador)

const transporter =
  SMTP_HOST && SMTP_USER && SMTP_PASS
    ? nodemailer.createTransport({
        host: SMTP_HOST,
        port: SMTP_PORT,
        secure: SMTP_PORT === 465,
        auth: { user: SMTP_USER, pass: SMTP_PASS },
      })
    : null;

const hits = new Map(); // ip -> timestamps
function limited(ip) {
  const now = Date.now();
  const arr = (hits.get(ip) || []).filter((t) => now - t < 3600_000);
  arr.push(now);
  hits.set(ip, arr);
  return arr.length > 5;
}

const clean = (v, max) => String(v ?? '').replace(/[\r\u0000]/g, '').trim().slice(0, max);
const send = (res, code, obj) => {
  res.writeHead(code, { 'Content-Type': 'application/json' });
  res.end(JSON.stringify(obj));
};

http
  .createServer((req, res) => {
    if (req.method === 'GET' && req.url === '/api/health') return send(res, 200, { ok: true, smtp: !!transporter });
    if (req.method === 'GET' && req.url === '/api/visits') return send(res, 200, { count: visits });
    if (req.method === 'POST' && req.url === '/api/visit') {
      const ua = String(req.headers['user-agent'] || '');
      const vip = clean(req.headers['x-forwarded-for'] || req.socket.remoteAddress, 80).split(',')[0];
      const day = new Date().toISOString().slice(0, 10);
      if (day !== seenDay) {
        seen.clear();
        seenDay = day;
      }
      const id = crypto.createHash('sha256').update(`${vip}|${ua}`).digest('hex');
      if (!BOT.test(ua) && !seen.has(id)) {
        seen.add(id);
        visits += 1;
        saveVisits();
      }
      return send(res, 200, { count: visits });
    }
    if (req.method !== 'POST' || req.url !== '/api/contact') return send(res, 404, { error: 'not_found' });

    const ip = clean(req.headers['x-forwarded-for'] || req.socket.remoteAddress, 80).split(',')[0];
    let body = '';
    req.on('data', (c) => {
      body += c;
      if (body.length > 20_000) req.destroy();
    });
    req.on('end', async () => {
      let d;
      try {
        d = JSON.parse(body);
      } catch {
        return send(res, 400, { error: 'invalid_json' });
      }
      if (d.website) return send(res, 200, { ok: true }); // honeypot
      if (limited(ip)) return send(res, 429, { error: 'rate_limited' });

      const m = {
        name: clean(d.name, 120),
        email: clean(d.email, 160),
        phone: clean(d.phone, 40),
        subject: clean(d.subject, 160),
        collegiate: clean(d.collegiate, 60),
        message: clean(d.message, 5000),
      };
      if (!m.name || !m.subject || !m.collegiate || !m.message || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(m.email))
        return send(res, 400, { error: 'invalid_fields' });

      const record = { ts: new Date().toISOString(), ip, ...m, mailed: false };
      try {
        if (transporter) {
          await transporter.sendMail({
            from: MAIL_FROM,
            to: MAIL_TO,
            replyTo: m.email,
            subject: `[Web PHI] ${m.subject}`,
            text: `Nombre: ${m.name}\nEmail: ${m.email}\nTeléfono: ${m.phone}\nNº colegiado: ${m.collegiate}\n\n${m.message}`,
          });
          record.mailed = true;
        }
      } catch (e) {
        console.error('smtp_error', e.message);
      }
      fs.appendFileSync(LOG, JSON.stringify(record) + '\n');
      // Stored on the NAS is enough to accept the message; mail is best effort.
      return send(res, 200, { ok: true, mailed: record.mailed });
    });
  })
  .listen(PORT, () => console.log(`contact-api on :${PORT} smtp=${!!transporter}`));
