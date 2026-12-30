document.addEventListener("DOMContentLoaded",()=>{
  const form=document.getElementById("order-form"); if(!form)return;
  const inputs=[...form.querySelectorAll('.quantity-control input')];
  const rub=n=>new Intl.NumberFormat("ru-RU").format(n);
  const value=i=>{const v=Number(i.value);return Number.isInteger(v)&&v>=0&&v<=30?v:0};
  function update(){let portions=0,sum=0;inputs.forEach(i=>{const q=value(i),s=q*Number(i.dataset.price);portions+=q;sum+=s;
    i.closest('.rd-row').querySelector('.rd-sum').textContent=q?`${q} × ${rub(i.dataset.price)} = ${rub(s)} ₽`:''});
    document.getElementById("cart-count").textContent=portions;document.getElementById("cart-total").textContent=rub(sum)}
  form.querySelectorAll('.quantity-control').forEach(c=>{const i=c.querySelector('input');
    const step=d=>{i.value=Math.max(0,Math.min(30,value(i)+d));update()};
    c.querySelector('.qty-minus').onclick=()=>step(-1);c.querySelector('.qty-plus').onclick=()=>step(1);i.oninput=update});
  update();
});
