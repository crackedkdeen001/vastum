# Vastum demo video

1. Start the frontend at http://localhost:5173 with `VITE_DEMO_MODE=true`.
2. `cd demo && npm install && npx playwright install ffmpeg`
3. `node scripts/record-app.js` records the app clips into `build/clips` (`node scripts/record-app.js dashboard` re-records just one).
4. `node scripts/build-video.js` records the cards (`cards/cards.html`), renders the captions, stitches everything and runs a 2-pass encode to `vastum-demo.mp4` (under 10 MB).

Edit scene timing and captions in `SEGMENTS` in `scripts/build-video.js`. Edit the impact numbers in `cards/cards.html`.
