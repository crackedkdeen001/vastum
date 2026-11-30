// Adds a text-to-speech narration track (Windows System.Speech) to vastum-demo.mp4.
// Replace with a human recording later by swapping build/voice/*.wav files and re-running.
// Usage: node scripts/add-voice.js
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');
const ffmpeg = require('ffmpeg-static');
const { ROOT, BUILD } = require('./lib');

// [start, end of slot, text] — times match the video timeline in voiceover.md
const LINES = [
  [0.6, 8.0, 'In Nigerian hospitals, every expired vial is money that could have treated a patient.'],
  [8.2, 18.0, 'Drugs expire on shelves. Others run out. Stock is tracked on paper, so nobody sees the loss.'],
  [18.2, 23.2, 'Vastum lets hospitals see, measure and cut medical supply waste.'],
  [23.6, 39.0, 'A nurse finds expired Ceftriaxone in the I.C.U. She picks the item, enters the quantity, the ward and the reason, and saves. The waste event is logged in seconds.'],
  [39.4, 57.8, 'Every log turns into naira. The dashboard shows waste value, waste rate and stockouts as live vitals, breaks waste down by reason and department, and tracks spend against waste, month by month.'],
  [58.0, 67.6, 'Vastum flags items below reorder level, and stock expiring within thirty days, so it can be used before it is lost.'],
  [68.0, 78.3, 'Analysts can compare spend and waste across four pandemic phases, to see when waste peaked.'],
  [78.6, 93.2, 'Hospitals do not start from zero. Upload an existing spreadsheet, map the columns, preview what is accepted or rejected, and import.'],
  [93.5, 100.8, 'Our impact assessment measures the waste value cut, stockouts prevented, and carbon emissions avoided.'],
  [101.2, 108.0, 'Vastum. Waste less. Treat more.'],
];

const dir = path.join(BUILD, 'voice');
fs.mkdirSync(dir, { recursive: true });
const ff = a => execFileSync(ffmpeg, ['-y', '-loglevel', 'error', ...a]);

// 1. Synthesize each line to WAV.
const ps = [
  'Add-Type -AssemblyName System.Speech',
  '$s = New-Object System.Speech.Synthesis.SpeechSynthesizer',
  '$v = $s.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name }',
  "if ($v -contains 'Microsoft Zira Desktop') { $s.SelectVoice('Microsoft Zira Desktop') }",
  '$s.Rate = 0',
  ...LINES.map(([, , t], i) => {
    const wav = path.join(dir, `line${i}.wav`);
    if (fs.existsSync(wav) && process.env.KEEP_WAVS) return '';
    return `$s.SetOutputToWaveFile('${wav}'); $s.Speak('${t.replace(/'/g, "''")}')`;
  }),
  '$s.SetOutputToNull()',
].join('\n');
fs.writeFileSync(path.join(dir, 'tts.ps1'), ps);
execFileSync('powershell', ['-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', path.join(dir, 'tts.ps1')]);

// 2. Speed up any line that overruns its slot, delay it into place, mix.
const durOf = f => {
  const out = (() => { try { return execFileSync(ffmpeg, ['-i', f], { stdio: 'pipe' }).toString(); } catch (e) { return e.stderr.toString(); } })();
  const [, h, m, s] = out.match(/Duration: (\d+):(\d+):([\d.]+)/);
  return +h * 3600 + +m * 60 + +s;
};
const inputs = [], filters = [];
LINES.forEach(([a, b], i) => {
  const f = path.join(dir, `line${i}.wav`);
  const d = durOf(f), slot = b - a;
  const tempo = d > slot ? Math.min(d / slot, 1.35) : 1;
  console.log(`line ${i}: ${d.toFixed(1)}s in ${slot.toFixed(1)}s slot${tempo > 1 ? ` (x${tempo.toFixed(2)})` : ''}`);
  inputs.push('-i', f);
  filters.push(`[${i}:a]aresample=44100,atempo=${tempo.toFixed(3)},adelay=${Math.round(a * 1000)}:all=1[a${i}]`);
});
const mix = `${filters.join(';')};${LINES.map((_, i) => `[a${i}]`).join('')}amix=inputs=${LINES.length}:normalize=0,loudnorm=I=-16:TP=-1.5,apad[out]`;
const voice = path.join(dir, 'voice.m4a');
ff([...inputs, '-filter_complex', mix, '-map', '[out]', '-t', '108.3', '-c:a', 'aac', '-b:a', '64k', voice]);

// 3. Mux onto the existing silent video (video stream copied, no re-encode).
const video = path.join(ROOT, 'vastum-demo.mp4');
const silent = path.join(BUILD, 'silent.mp4');
if (!fs.existsSync(silent)) fs.copyFileSync(video, silent);
ff(['-i', silent, '-i', voice, '-map', '0:v', '-map', '1:a', '-c', 'copy', '-shortest', '-movflags', '+faststart', video]);
console.log(`vastum-demo.mp4 with voice: ${(fs.statSync(video).size / 1048576).toFixed(2)} MB`);
