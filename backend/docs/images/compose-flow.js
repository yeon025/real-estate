// analysis-flow.png을 2행 레이아웃으로 합성하는 스크립트.
// 사용법 (jimp 설치 필요: npm install jimp):
//   npx -y @mermaid-js/mermaid-cli -i analysis-flow-row1.mmd -o analysis-flow-row1.png -b white -w 2000 -s 3
//   npx -y @mermaid-js/mermaid-cli -i analysis-flow-row2.mmd -o analysis-flow-row2.png -b white -w 2400 -s 3
//   node annotate-flow.js analysis-flow-row2.png <note1.png> <note2.png> analysis-flow-row2-annotated.png
//   node compose-flow.js analysis-flow-row1.png analysis-flow-row2-annotated.png analysis-flow.png
// (row2의 모듈5→4, 6→5 역방향 분기 화살표는 annotate-flow.js가 그려 넣는다. 자세한 내용은 그 파일 참고.)
const { Jimp, rgbaToInt, intToRGBA } = require("jimp");

async function main() {
  const row1 = await Jimp.read(process.argv[2]);
  const row2 = await Jimp.read(process.argv[3]);
  const outPath = process.argv[4];

  const gap = 160;
  const margin = 20;
  const width = Math.max(row1.width, row2.width) + margin * 2;
  const height = row1.height + gap + row2.height + margin * 2;

  const canvas = new Jimp({ width, height, color: 0xffffffff });
  canvas.composite(row1, margin, margin);
  canvas.composite(row2, margin, margin + row1.height + gap);

  // connector: from near-right of row1 (under module 3) down, across, down into module 4 (left of row2)
  const x1 = margin + row1.width - 760;
  const y1 = margin + row1.height;
  const x2Local = 330; // x position within row2 image, over module 4's column
  const x2 = margin + x2Local;
  const yMid = y1 + Math.floor(gap / 2);

  // find the actual top edge of module 4's box in row2 (columns differ in height/centering)
  let topLocalY = 0;
  const isWhite = (x, y) => {
    const { r, g, b } = intToRGBA(row2.getPixelColor(x, y));
    return r > 250 && g > 250 && b > 250;
  };
  for (let y = 0; y < row2.height; y++) {
    if (!isWhite(x2Local, y)) {
      topLocalY = y;
      break;
    }
  }
  const y2 = margin + row1.height + gap + topLocalY;

  const gray = rgbaToInt(90, 90, 90, 255);
  const thickness = 5;

  function vline(x, yStart, yEnd) {
    for (let y = yStart; y <= yEnd; y++) {
      for (let t = -Math.floor(thickness / 2); t <= Math.floor(thickness / 2); t++) {
        canvas.setPixelColor(gray, x + t, y);
      }
    }
  }
  function hline(xStart, xEnd, y) {
    const [a, b] = xStart <= xEnd ? [xStart, xEnd] : [xEnd, xStart];
    for (let x = a; x <= b; x++) {
      for (let t = -Math.floor(thickness / 2); t <= Math.floor(thickness / 2); t++) {
        canvas.setPixelColor(gray, x, y + t);
      }
    }
  }

  vline(x1, y1, yMid);
  hline(x1, x2, yMid);
  vline(x2, yMid, y2);

  // arrowhead at (x2, y2) pointing down
  const ah = 16;
  for (let i = 0; i < ah; i++) {
    for (let t = -(ah - i); t <= (ah - i); t++) {
      canvas.setPixelColor(gray, x2 + t, y2 - ah + i);
    }
  }

  await canvas.write(outPath);
  console.log("written", outPath, width, height);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
