from pathlib import Path
import json,zipfile,hashlib,sys
from xml.etree import ElementTree as ET
import numpy as np
import trimesh as tm
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

ROOT=Path(__file__).resolve().parents[2]
OUT=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else ROOT/'outputs/hilal-button-v1'
D=OUT/'supports'
report=json.loads((D/'support-report.json').read_text())
ns='http://schemas.microsoft.com/3dmanufacturing/core/2015/02'
ET.register_namespace('',ns)
def node(parent,tag,**attrs):
 return ET.SubElement(parent,'{'+ns+'}'+tag,{k:str(v) for k,v in attrs.items()})

fig=plt.figure(figsize=(15,6))
for index,part in enumerate(report['parts']):
 name=part['part']
 model=tm.load(OUT/'print'/(name+'.stl'),force='mesh')
 support=tm.load(D/(name+'-supports.stl'),force='mesh')
 points=np.array(part['contactPoints'])[:,:3];points[:,2]-=report['topBottomGapMM']
 _,distances,_=tm.proximity.closest_point(support,points)
 part['maxDistanceToSupportAtSampleMM']=float(distances.max())
 part['sampleFractionWithin1mm']=float(np.mean(distances<=1))
 # A 3MF build item keeps model and sacrificial support in one coordinate frame.
 root=ET.Element('{'+ns+'}model',{'unit':'millimeter','{http://www.w3.org/XML/1998/namespace}lang':'en-US'})
 resources=node(root,'resources')
 for ident,mesh,label in [(1,model,name),(2,support,'REMOVABLE SUPPORT')]:
  obj=node(resources,'object',id=ident,type='model',name=label)
  geom=node(obj,'mesh');vertices=node(geom,'vertices')
  for v in mesh.vertices:node(vertices,'vertex',x=f'{v[0]:.6f}',y=f'{v[1]:.6f}',z=f'{v[2]:.6f}')
  triangles=node(geom,'triangles')
  for f in mesh.faces:node(triangles,'triangle',v1=f[0],v2=f[1],v3=f[2])
 group=node(resources,'object',id=3,type='model',name=name+' with removable supports')
 components=node(group,'components');node(components,'component',objectid=1);node(components,'component',objectid=2)
 build=node(root,'build');node(build,'item',objectid=3)
 with zipfile.ZipFile(D/(name+'-supported.3mf'),'w',zipfile.ZIP_DEFLATED) as z:
  z.writestr('[Content_Types].xml','<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
  z.writestr('_rels/.rels','<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
  z.writestr('3D/3dmodel.model',ET.tostring(root,encoding='utf-8',xml_declaration=True))
 ax=fig.add_subplot(1,3,index+1,projection='3d')
 for mesh,color in [(model,'#697a87'),(support,'#e59437')]:
  ax.add_collection3d(Poly3DCollection(mesh.triangles,facecolor=color,edgecolor='none',alpha=.9))
 lo,hi=model.bounds;center=(lo+hi)/2;extent=max(hi-lo)*.55
 ax.set_xlim(center[0]-extent,center[0]+extent);ax.set_ylim(center[1]-extent,center[1]+extent);ax.set_zlim(0,max(hi[2],extent*2));ax.set_box_aspect([1,1,max(hi[2],extent*2)/(extent*2)])
 ax.view_init(elev=22,azim=-58);ax.set_axis_off()
 ax.set_title(name+'\n'+str(round(part['supportGramsPETG'],2))+' g PETG',fontsize=11)
print([(p['part'],p['maxDistanceToSupportAtSampleMM'],p['sampleFractionWithin1mm']) for p in report['parts']])
fig.suptitle('Button V1 · removable supports in orange',fontsize=18)
fig.tight_layout();fig.savefig(D/'support-preview.png',dpi=140);plt.close(fig)
(D/'support-report.json').write_text(json.dumps(report,indent=2))
text='''# Поддержки Button V1

Каждый файл *-supported.3mf содержит исходную деталь и отдельную съёмную поддержку в общих координатах. Файлы *-supports.stl содержат только поддержку.

## Загрузка в слайсер

Предпочтительно открыть один supported.3mf как составной объект. Сохранить ориентацию и взаимное расположение частей. Основание детали должно оставаться на столе, поддержку отдельно на стол не опускать. Если слайсер разделил составной объект, сначала объединить его части с сохранением координат.

Альтернатива — одновременно импортировать исходный STL из папки print и соответствующий supports.stl как части одного объекта. Импорт по одному с автоматическим центрированием нарушит посадку поддержек.

## Настройки

Сопло 0,4 мм. Слой 0,16 мм. Один и тот же материал у модели и поддержек. Поддержки представлены готовой геометрией — автоматическую генерацию поддержек в слайсере выключить. Для части REMOVABLE SUPPORT выставить 100% заполнение и переменную ширину линий (Arachne), чтобы сохранились стойки 0,48 мм. Для исходной модели использовать её обычный профиль. Если слайсер объединяет настройки частей, использовать 100% заполнение всего объекта для первого испытания.

Заданы вертикальный зазор 0,24 мм, боковой зазор 0,30 мм, плотный интерфейс толщиной 0,64 мм. Реальный зазор зависит от округления слоёв слайсером. Проверить в послойном просмотре, что между поддержкой и деталью остаётся хотя бы один свободный слой. Начать с маленького держателя: проверить отделение поддержки на своём филаменте.

## Снятие

Полностью охладить деталь. Поддержки разбирать небольшими участками тонкогубцами и кусачками. Тонкие минареты придерживать рядом с местом отделения. Для основания опоры вынимаются через открытую чашу до сборки лампы. Поддержки не входят в окончательную конструкцию.

## Проверка

Автоматически проверены замкнутость оболочек, отсутствие пересечений с моделью и соответствие исходным STL по SHA256. Вертикальные лучи определяют опору под поверхностями, наклонёнными более чем на 45° от вертикали. Сетка выборок 0,8 мм. Малые элементы и мосты требуют просмотра траекторий в слайсере. Физическое испытание печатью и проверка в вашем слайсере ещё не проведены. Готовых траекторий G-code в комплекте нет.
'''
(D/'README.md').write_text(text,encoding='utf-8')
with zipfile.ZipFile(OUT/'hilal-button-v1-supported.zip','w',zipfile.ZIP_DEFLATED) as z:
 for p in D.iterdir():z.write(p,'supports/'+p.name)
 for p in (OUT/'print').glob('*.stl'):z.write(p,'print/'+p.name)
