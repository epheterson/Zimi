/* ZimiGames: themed word lists for the word games (Word Search, Guess the Word), one set per language, written for these games.
   Plain data, no logic: each theme is one string of everyday single words, lower case, separated by spaces. Our own text, CC0.
   The theme names are in the string table (words.theme.<id>); every language carries the same four themes. */
(function (root) {
  'use strict';
  root.ZimiWords = {
    en: {
      animals: 'tiger zebra monkey giraffe dolphin eagle spider lizard parrot donkey rabbit beaver camel falcon gorilla hamster jaguar otter panda walrus',
      food: 'bread butter cheese honey pepper salad noodle onion garlic lemon cherry mango tomato potato cookie pancake yogurt walnut pumpkin spinach',
      nature: 'river forest meadow valley island desert canyon glacier thunder breeze pebble ocean jungle volcano rainbow sunrise harbor prairie lagoon summit',
      home: 'window kitchen pillow blanket mirror candle carpet closet garden ladder bucket hammer teapot curtain drawer faucet basket bottle cushion shelf'
    },
    ar: {
      animals: 'أسد فيل قرد حصان جمل ذئب نمر دجاجة بقرة حمار ثعلب غزال سمكة ضفدع زرافة بطة عصفور خروف دب فأر',
      food: 'خبز لبن جبن عسل ملح سكر تفاح موز رز بيض لحم سمك تمر زيت شاي قهوة حليب بطاطس عنب برتقال',
      nature: 'جبل نهر بحر شمس قمر نجم مطر ثلج رياح سحاب غابة صحراء وادي جزيرة شاطئ شلال سماء عاصفة برق رمل',
      home: 'باب نافذة سرير كرسي طاولة مطبخ سجاد مرآة وسادة غرفة سقف جدار مصباح خزانة ستارة صحن كوب ملعقة سكين حمام'
    },
    de: {
      animals: 'katze hund pferd ziege schwein esel affe hase igel maus vogel fisch ente gans fuchs wolf bär löwe tiger schlange',
      food: 'brot butter käse honig salz zucker apfel birne milch suppe nudeln reis kuchen wurst banane tomate gurke schinken pizza kirsche',
      nature: 'berg wald fluss meer strand wiese blume baum wolke regen schnee sturm blitz donner nebel insel wüste hügel felsen himmel',
      home: 'tisch stuhl bett sofa lampe fenster schrank spiegel teppich küche kissen decke regal vorhang dusche wanne herd ofen treppe balkon'
    },
    es: {
      animals: 'perro gato caballo vaca oveja cerdo pájaro conejo ratón tigre león jirafa mono pato gallina tortuga delfín ballena zorro burro',
      food: 'queso leche arroz huevo carne pollo pescado manzana naranja plátano tomate patata sopa fruta galleta helado miel azúcar cebolla limón',
      nature: 'montaña bosque playa isla lago valle desierto nube lluvia nieve viento tormenta volcán cielo arena colina selva trueno rayo cueva',
      home: 'casa mesa silla cama sofá lámpara ventana puerta cocina baño espejo alfombra cortina almohada manta armario techo suelo estante cuadro'
    },
    fr: {
      animals: 'chat chien cheval vache mouton cochon lapin souris poule canard renard loup ours singe tigre lion girafe tortue dauphin baleine',
      food: 'pain beurre fromage lait sucre pomme poire fraise cerise banane tomate soupe gâteau miel poulet poisson salade citron pâtes oignon',
      nature: 'montagne rivière forêt plage vallée désert nuage pluie neige vent orage volcan ciel sable colline jungle tonnerre éclair soleil océan',
      home: 'maison table chaise canapé lampe fenêtre porte cuisine miroir tapis rideau oreiller couette armoire plafond escalier balcon bureau étagère salon'
    },
    he: {
      animals: 'כלב חתול סוס פרה כבש חמור ארנב דג ציפור נחש פיל אריה קוף דוב זאב תרנגול צב דולפין ברווז גמל',
      food: 'לחם חמאה גבינה חלב דבש מלח סוכר ביצה עוף תפוח בננה עגבניה מלפפון אורז פיצה עוגה שוקולד מרק בצל תות',
      nature: 'נהר אגם יער מדבר שמש ירח כוכב ענן גשם שלג רוח סערה ברק חול עמק חוף שמיים גבעה מפל סלע',
      home: 'בית דלת חלון מיטה כיסא שולחן ספה מטבח מראה שטיח וילון כרית שמיכה ארון מנורה גג קיר רצפה מדף אמבטיה'
    },
    hi: {
      animals: 'कुत्ता बिल्ली घोड़ा गाय बकरी हाथी शेर बंदर भालू खरगोश मछली चिड़िया तोता मोर हिरण ऊँट गधा भेड़ मेंढक साँप',
      food: 'रोटी चावल दूध दही पनीर मक्खन शहद नमक चीनी आलू प्याज टमाटर सेब केला आम अंगूर दाल समोसा मिठाई खीर',
      nature: 'पहाड़ नदी जंगल समुद्र झील बादल बारिश हवा बर्फ सूरज चाँद तारा आकाश रेगिस्तान घाटी झरना द्वीप तूफान बिजली मैदान',
      home: 'घर दरवाज़ा खिड़की कमरा रसोई बिस्तर कुर्सी मेज़ तकिया कंबल दीवार छत पंखा शीशा अलमारी चादर परदा सीढ़ी बर्तन झाड़ू'
    },
    pt: {
      animals: 'cachorro gato cavalo vaca ovelha porco pássaro coelho rato tigre leão girafa macaco pato galinha jacaré golfinho baleia raposa burro',
      food: 'leite queijo arroz feijão carne frango peixe maçã laranja banana tomate batata sopa fruta bolo açúcar salada cebola manteiga limão',
      nature: 'montanha floresta praia ilha lago vale deserto nuvem chuva neve vento vulcão areia colina selva trovão raio oceano cascata gelo',
      home: 'casa mesa cadeira cama sofá lâmpada janela porta cozinha banheiro espelho tapete cortina almofada cobertor armário teto chão estante quadro'
    },
    ru: {
      animals: 'собака кошка лошадь корова свинья заяц лиса волк медведь тигр слон жираф белка утка курица осёл мышь дельфин лягушка верблюд',
      food: 'хлеб масло молоко сахар соль яблоко груша банан лимон каша мясо рыба яйцо картошка помидор огурец морковь печенье конфета арбуз',
      nature: 'гора река море озеро поле пустыня остров долина облако дождь ветер гроза солнце небо радуга туман болото пляж холм роса',
      home: 'стол стул кровать диван лампа окно дверь кухня зеркало ковёр штора подушка одеяло шкаф потолок лестница ванна полка стена чайник'
    },
    zh: {
      animals: '老虎 大象 猴子 熊猫 兔子 狮子 老鼠 青蛙 小鸟 蝴蝶 鸭子 公鸡 小猪 绵羊 山羊 海豚 乌龟 蜜蜂 松鼠 骆驼',
      food: '米饭 面条 面包 牛奶 鸡蛋 苹果 香蕉 西瓜 橙子 蛋糕 饼干 饺子 包子 豆腐 青菜 牛肉 巧克力 冰淇淋 蜂蜜 葡萄',
      nature: '高山 河流 大海 森林 沙漠 湖泊 草原 岛屿 瀑布 太阳 月亮 星星 白云 下雨 下雪 大风 彩虹 雷电 山谷 海滩',
      home: '窗户 房间 厨房 卧室 客厅 桌子 椅子 沙发 床铺 枕头 被子 镜子 地毯 窗帘 台灯 书架 衣柜 冰箱 门口 浴室'
    }
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);
