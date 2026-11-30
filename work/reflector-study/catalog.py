from pathlib import Path
from html import escape as e
ROOT=Path(__file__).resolve().parents[2]
dist=ROOT/'dist'
groups=[
('battery','Без пайки',[
('Hilal Reflex','LED в основании, зеркало под крышкой. Новая оптическая схема для батарейного фонарика.','reflector/model-preview.jpg',[('3D и тень','reflector/index.html'),('Комплект STL','reflector/hilal-reflector-test.zip')]),
('Hilal Button V1','Готовый LED на стойке с короткой прозрачной втулкой. Есть вариант основания для печати без поддержек.','button-v1/final-shadow.png',[('3D и тень','button-v1/review.html'),('Основание без поддержек','button-v1/support-free/review-3d.html'),('STL основания','button-v1/support-free/wall-base-support-free.stl')])]),
('open','Открытый корпус',[
('Hilal Open V3','Светодиод на плате, алюминиевый теплоотвод и съёмная лицевая крышка. Сборка с пайкой.','open-v3/head-cover-face.png',[('Открыть V3','open-v3/review.html'),('Комплект STL','open-v3/hilal-open-v3-test.zip')]),
('Hilal Open V2','Предыдущая открытая конструкция с центральной стойкой.','open-v2/render/mechanical-assembled.png',[('Открыть V2','open-v2/review.html'),('Комплект STL','open-v2/hilal-open-v2-prototype.zip')]),
('Hilal Budget','Бюджетная версия со сменным картриджем и колпачком на защёлке.','budget/render/mechanical-assembled.png',[('Открыть Budget','budget/review.html'),('Комплект STL','budget/hilal-budget-prototype.zip')])]),
('tube','С акриловым корпусом',[
('Hilal USB · квадрат','Крышка цвета слоновой кости с золотистыми вставками, рисунок 57 × 61 см и центральный выход кабеля.','tube-usb-square/preview.jpg',[('3D и тень','tube-usb-square/index.html'),('Комплект STL','tube-usb-square/hilal-usb-square.zip')]),
('Hilal USB · зеркало','Светодиод у стены и сменное зеркало под крышкой. Сравните мощность, резкость силуэта и освещённость.','tube-mirror/projection.jpg',[('Симуляция и 3D','tube-mirror/index.html'),('Прототип · STL','tube-mirror/kit.zip')]),
('Hilal USB','Питание 5 В от USB-адаптера. Кабель выходит вниз у стены. Передняя крышка снимается отдельно.','tube-usb/inside.jpg',[('Открыть USB-версию','tube-usb/index.html'),('Комплект STL','tube-usb/hilal-tube-usb.zip')]),
('Hilal с акриловой трубой','Круглый медальон и батарейный модуль с наружной прозрачной гильзой.','hilal/render/mechanical-assembled.png',[('Открыть модель','hilal/review.html'),('Комплект STL','hilal/hilal-kit.zip')])]),
('motion','Подвижная тень',[
('Ночной лотос','Настенное кольцо Ø400 мм с подвижными лепестками и регулировкой скорости.','',[('Открыть лотос','ring/flower.html')]),
('Кольцо в движении','Кольцо с 12 источниками для анимации тени геометрических фигур.','',[('Открыть кольцо','ring/index.html')])]),
('patterns','Вставки и генератор',[
('Вставки для открытой лампы','Пять тематических рисунков для открытой конструкции.','inserts/mosque/final-shadow.png',[('Выбрать рисунок','inserts/index.html')]),
('Вставки для трубы','Пять рисунков с геометрией для наружной акриловой трубы.','tube-inserts/rosette/final-shadow.png',[('Выбрать рисунок','tube-inserts/index.html')]),
('Свой рисунок','Загрузка референса, настройка силуэта и расчёт в генераторе прежней конструкции.','',[('Загрузить рисунок','generator.html')])])]
tags=''.join(f'<a href="#{key}" data-filter="{key}">{e(label)}</a>' for key,label,_ in groups)
sections=[]
for key,label,rows in groups:
    cards=[]
    for name,desc,img,links in rows:
        picture=f'<img loading="lazy" src="{img}" alt="">' if img else ''
        links=''.join(f'<a class="action {"dark" if i==0 else ""}" href="{url}">{e(text)}</a>' for i,(text,url) in enumerate(links))
        cards.append(f'<article class="card">{picture}<h3>{e(name)}</h3><p>{e(desc)}</p><div class="actions">{links}</div></article>')
    sections.append(f'<section class="group" id="{key}"><h2>{e(label)}</h2><div class="grid">{"".join(cards)}</div></section>')
html=f'''<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Hilal · каталог ламп</title><link rel="stylesheet" href="catalog.css"><header><a class="brand" href="index.html">HILAL <span>/</span> SHADOWFORGE</a></header><main><p class="over">Модели для домашней печати</p><h1>Выберите лампу</h1><nav class="pills" aria-label="Категории"><a href="#all" data-filter="all">Все</a>{tags}</nav>{''.join(sections)}</main><script src="catalog.js"></script></html>'''
(dist/'index.html').write_text(html,encoding='utf-8')
