import os, sqlite3, secrets, random, asyncio
from aiogram import Bot, Dispatcher, F
from aiohttp import web
import logging
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from dotenv import load_dotenv
load_dotenv()
TOKEN=os.getenv('BOT_TOKEN'); ADMIN=int(os.getenv('ADMIN_ID','0'))
if not TOKEN: raise SystemExit('Укажите BOT_TOKEN в .env')
bot=Bot(TOKEN); dp=Dispatcher(); db=sqlite3.connect('food.db')
db.executescript('CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY); CREATE TABLE IF NOT EXISTS cart(uid INTEGER,item TEXT,qty INTEGER,PRIMARY KEY(uid,item)); CREATE TABLE IF NOT EXISTS codes(code TEXT PRIMARY KEY,amount INTEGER,used INTEGER DEFAULT 0,uid INTEGER,prize TEXT); CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY AUTOINCREMENT,uid INTEGER,total INTEGER,details TEXT);'); db.commit()
MENU={'burger':('🍔 Чизбургер',350),'pizza':('🍕 Пепперони',650),'fries':('🍟 Картофель фри',150),'cola':('🥤 Кола',100),'roll':('🌯 Ролл с курицей',290),'cake':('🍰 Чизкейк',220)}
waiting=set()
def kb(*rows): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t,callback_data=c) for t,c in row] for row in rows])
HOME=kb([('🍔 Меню','menu'),('🛒 Корзина','cart')],[('💳 Оплата','pay'),('🚚 Доставка','delivery')],[('🔥 Акции','promo'),('🎁 Колесо удачи','wheel')])
BACK=kb([('🏠 Главная','home')])
async def home(m): await m.answer('🍔 FOOD EXPRESS\n\nВкусная еда и подарки к следующему заказу!\n🕒 Ориентир доставки: 30–45 минут\n\nДемонстрационное заведение. Реальные заказы и платежи не принимаются.',reply_markup=HOME)
@dp.message(CommandStart())
async def start(m):
 db.execute('INSERT OR IGNORE INTO users VALUES (?)',(m.from_user.id,)); db.commit(); await home(m)
@dp.callback_query()
async def click(c):
 u=c.from_user.id; m=c.message; a=c.data; await c.answer()
 if a=='home': waiting.discard(u); await home(m)
 elif a=='menu': await m.answer('🍽 Наше меню',reply_markup=kb(*[[(f'{n} — {p} ₽  ＋','add:'+k)] for k,(n,p) in MENU.items()],[('🛒 Корзина','cart'),('🏠 Главная','home')]))
 elif a.startswith('add:'):
  k=a[4:];
  if k not in MENU:return
  db.execute('INSERT INTO cart VALUES (?,?,1) ON CONFLICT(uid,item) DO UPDATE SET qty=qty+1',(u,k));db.commit();await m.answer(f'Добавлено: {MENU[k][0]}',reply_markup=kb([('🍔 Меню','menu'),('🛒 Корзина','cart')]))
 elif a in ('cart','checkout'):
  rows=db.execute('SELECT item,qty FROM cart WHERE uid=?',(u,)).fetchall(); total=sum(MENU[k][1]*q for k,q in rows); details='\n'.join(f'{MENU[k][0]} × {q} — {MENU[k][1]*q} ₽' for k,q in rows)
  if not rows: await m.answer('Корзина пуста.',reply_markup=HOME);return
  if a=='cart': await m.answer(f'🛒 Корзина\n{details}\n\nИтого: {total} ₽',reply_markup=kb([('✅ Демо-заказ','checkout'),('🗑 Очистить','clear')],[('🏠 Главная','home')]))
  else:
   cur=db.execute('INSERT INTO orders(uid,total,details) VALUES (?,?,?)',(u,total,details)); oid=cur.lastrowid;db.execute('DELETE FROM cart WHERE uid=?',(u,));db.commit();await m.answer(f'✅ Демо-заказ №{oid} оформлен.\n{details}\nИтого: {total} ₽\nОжидание: 30–45 минут (пример).\nКод акции выдаёт администратор после подтверждения заказа.',reply_markup=HOME)
   if ADMIN:
    try: await bot.send_message(ADMIN,f'Демо-заказ #{oid} от {u}\n{details}\nИтого {total} ₽')
    except Exception: pass
 elif a=='clear': db.execute('DELETE FROM cart WHERE uid=?',(u,));db.commit();await m.answer('Корзина очищена.',reply_markup=HOME)
 elif a=='pay': await m.answer('💳 Оплата\nРеквизиты добавит владелец. В демо платежи не принимаются.',reply_markup=BACK)
 elif a=='delivery': await m.answer('🚚 Ориентировочное ожидание: 30–45 минут. В демо время фиксированное.',reply_markup=BACK)
 elif a=='promo': await m.answer('🔥 Акция: получите подарок к следующему заказу! Один подтверждённый заказ — один код. Демо-условия.',reply_markup=BACK)
 elif a=='wheel': waiting.add(u);await m.answer('🎁 Введите одноразовый код заказа. Для теста администратор может создать код командой /code 1500.',reply_markup=BACK)
@dp.message(Command('id'))
async def ident(m): await m.answer(str(m.from_user.id))
@dp.message(Command('code'))
async def code(m):
 if m.from_user.id!=ADMIN:return
 try: amount=int(m.text.split()[1]); assert amount>0
 except Exception: await m.answer('Пример: /code 1500');return
 s=secrets.token_hex(4).upper();db.execute('INSERT INTO codes(code,amount) VALUES (?,?)',(s,amount));db.commit();await m.answer(f'Одноразовый код: {s}\nСумма заказа: {amount} ₽')
@dp.message(Command('broadcast'))
async def broadcast(m):
 if m.from_user.id!=ADMIN:return
 text=m.text.partition(' ')[2].strip()
 if not text: await m.answer('Пример: /broadcast Новая акция!');return
 n=0
 for (u,) in db.execute('SELECT id FROM users').fetchall():
  try: await bot.send_message(u,text);n+=1;await asyncio.sleep(.05)
  except Exception: pass
 await m.answer(f'Доставлено: {n}')
@dp.message(F.text)
async def spin(m):
 u=m.from_user.id
 if u not in waiting: await m.answer('Выберите действие:',reply_markup=HOME);return
 s=m.text.strip().upper(); row=db.execute('SELECT amount,used FROM codes WHERE code=?',(s,)).fetchone()
 if not row or row[1]:await m.answer('Код неверный или уже использован.');return
 prizes=['Скидка 5%','Напиток','Картофель фри','Десерт','Скидка 15%']; weights=[50,25,15,8,2] if row[0]<1500 else [25,25,20,20,10]
 prize=random.SystemRandom().choices(prizes,weights)[0]
 cur=db.execute('UPDATE codes SET used=1,uid=?,prize=? WHERE code=? AND used=0',(u,prize,s));db.commit()
 if cur.rowcount!=1:await m.answer('Код уже использован.');return
 waiting.discard(u);await m.answer(f'🎉 Ваш подарок: {prize}!\nКод погашен: {s}\nПодарок к следующему заказу (демо).',reply_markup=HOME)
async def health(request):
    return web.Response(text="OK")

async def main():
    logging.basicConfig(level=logging.INFO)
    app = web.Application()
    app.router.add_get('/', health)
    app.router.add_get('/health', health)
    runner = web.AppRunner(app)
    await runner.setup()
    try:
        port = int(os.getenv('PORT', '3000'))
        await web.TCPSite(runner, '0.0.0.0', port).start()
        logging.info('HTTP health server listening on port %s', port)
        await dp.start_polling(bot)
    finally:
        await runner.cleanup()
        await bot.session.close()
if __name__=='__main__': asyncio.run(main())
