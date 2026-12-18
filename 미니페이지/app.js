const buttons = document.querySelectorAll('.filter');
const cards = document.querySelectorAll('.card');
const count = document.getElementById('count');

// 선택한 분류의 카드만 보이게 하고, 보이는 카드 수로 건수 표시를 바꾼다
function applyFilter(category) {
  let visible = 0;
  cards.forEach(card => {
    const show = category === 'all' || card.dataset.category === category;
    card.hidden = !show;
    if (show) visible++;
  });
  count.textContent = visible;
}

buttons.forEach(btn => {
  btn.addEventListener('click', () => {
    buttons.forEach(b => {
      b.classList.toggle('active', b === btn);
      b.setAttribute('aria-pressed', b === btn);
    });
    applyFilter(btn.dataset.filter);
  });
});

// 처음에는 전체 보기
applyFilter('all');
