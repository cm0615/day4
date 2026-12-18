const buttons = document.querySelectorAll('.filter');
const cards = document.querySelectorAll('.card');
const count = document.getElementById('count');

// 처음 건수 표시
count.textContent = cards.length;

buttons.forEach(btn => {
  btn.addEventListener('click', () => {
    buttons.forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    // TODO: 선택한 분류(btn.dataset.filter)의 카드만 보이게 하기
    // TODO: 보이는 카드 수로 건수 표시 바꾸기
  });
});
