// analysis-flow-row2.png에 모듈 6→5, 5→4 역방향 분기 화살표를 박스에서 직접 갈라지도록 그려 넣는 스크립트.
// 사용법 (jimp 설치 필요: npm install jimp):
//   npx -y @mermaid-js/mermaid-cli -i analysis-flow-row2.mmd -o analysis-flow-row2.png -b white -w 2400 -s 3
//   npx -y @mermaid-js/mermaid-cli -i analysis-flow-note1.mmd -o analysis-flow-note1.png -b transparent -w 400 -s 3
//   npx -y @mermaid-js/mermaid-cli -i analysis-flow-note2.mmd -o analysis-flow-note2.png -b transparent -w 400 -s 3
//   node annotate-flow.js analysis-flow-row2.png analysis-flow-note1.png analysis-flow-note2.png analysis-flow-row2-annotated.png
//
// 이후 compose-flow.js에는 row2 원본 대신 이 스크립트의 출력(annotated)을 넘긴다.
const { Jimp, rgbaToInt } = require("jimp");

async function main() {
  const [, , rowPath, note1Path, note2Path, outPath] = process.argv;
  const row = await Jimp.read(rowPath);
  const note1 = await Jimp.read(note1Path);
  const note2 = await Jimp.read(note2Path);

  // 본문과 같은 폰트 크기(16px)로 렌더링된 라벨을 모듈 사이 좁은 통로 폭에 맞춰 축소한다.
  // (작게 렌더링하면 한글 글자가 뭉개져 오히려 안 보이므로, 크게 그린 뒤 리사이즈한다.)
  const labelWidth = 230;
  note1.resize({ w: labelWidth });
  note2.resize({ w: labelWidth });

  const gray = rgbaToInt(90, 90, 90, 255);
  const thickness = 6;

  function dashOn(pos, dashLen = 14, gapLen = 10) {
    return (pos % (dashLen + gapLen)) < dashLen;
  }

  function hline(xStart, xEnd, y) {
    const [a, b] = xStart <= xEnd ? [xStart, xEnd] : [xEnd, xStart];
    for (let x = a; x <= b; x++) {
      if (!dashOn(x - a)) continue;
      for (let t = -Math.floor(thickness / 2); t <= Math.floor(thickness / 2); t++) {
        row.setPixelColor(gray, x, y + t);
      }
    }
  }
  function vline(x, yStart, yEnd) {
    const [a, b] = yStart <= yEnd ? [yStart, yEnd] : [yEnd, yStart];
    for (let y = a; y <= b; y++) {
      if (!dashOn(y - a)) continue;
      for (let t = -Math.floor(thickness / 2); t <= Math.floor(thickness / 2); t++) {
        row.setPixelColor(gray, x + t, y);
      }
    }
  }
  function arrowLeft(x, y) {
    // 왼쪽을 가리키는 삼각형, 꼭짓점은 (x,y)
    const ah = 20;
    for (let i = 0; i < ah; i++) {
      for (let t = -(ah - i); t <= (ah - i); t++) {
        row.setPixelColor(gray, x + ah - i, y + t);
      }
    }
  }

  function elbowToLeftEdge(start, corridorX, targetY, targetLeftX, label) {
    // start: 출발 박스의 좌측 모서리 바깥 지점
    // corridorX: 모듈 사이 빈 공간을 수직으로 지나가는 x좌표
    // targetLeftX/targetY: 도착 박스 좌측 모서리, 화살촉이 여기서 끝남
    hline(start.x, corridorX, start.y);
    vline(corridorX, start.y, targetY);
    hline(corridorX, targetLeftX, targetY);
    arrowLeft(targetLeftX, targetY);
    const midY = Math.round((start.y + targetY) / 2);
    row.composite(label, corridorX - Math.round(label.width / 2), midY - Math.round(label.height / 2));
  }

  // analysis-flow-row2.png 기준 박스 좌표 (rankSpacing·fontSize 변경 시 find_boxes로 재측정 필요)
  // D1 필수 자료 판별 (모듈4): x100-472 y228-362 cy=295
  // E2 최종 답변 생성 (모듈5): x686-1060 y772-904 cy=838
  // F2 수치 검증·재작성 (모듈6): x1364-1788 y364-498 cy=431

  // 모듈5 최종 답변 생성 -> 모듈4 필수 자료 판별 (Tool 미사용 · 호출 한도 남음)
  elbowToLeftEdge({ x: 686, y: 838 }, 579, 295, 472, note1);

  // 모듈6 수치 검증·재작성 -> 모듈5 최종 답변 생성 (미확인 수치 재검증)
  elbowToLeftEdge({ x: 1364, y: 431 }, 1212, 838, 1060, note2);

  await row.write(outPath);
  console.log("written", outPath);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
