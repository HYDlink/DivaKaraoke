#!/usr/bin/env python3
"""验证全量缺标恢复涉及的真实句及来源保护边界。"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools/furigana_runtime'))
from janome.tokenizer import Tokenizer
from generate_furigana_sidecar import generate_line_ruby
from repair_furigana_library import check_spans


def main() -> int:
    """核对典型恢复、普通引语不误作注音、数字组读音和参考来源区分。"""
    sys.stdout.reconfigure(encoding='utf-8');sys.stderr.reconfigure(encoding='utf-8');tokenizer = Tokenizer()
    examples = [
        ('ticktack ticktack 結んで開いて','TICK TOCK TICK TOCK musunde hiraite',{'結':'むす','開':'ひら'}),
        ('ticktack ticktack 円を描いて','TICK TOCK TICK TOCK en wo kaite',{'円':'えん','描':'か'}),
        ('君好みアーカイブ 惨敗もマージン','kimigonomi ARCHIVE sanpai mo MARGIN',{'君好':'きみごの','惨敗':'さんぱい'}),
        ('忘れて(笑)','wasurete (lol)',{'忘':'わす','笑':'わらい'}),
        ('僕は 「有罪」','boku wa GUILTY',{'僕':'ぼく','有罪':'ぎるてぃい'}),
        ('14歳も　40歳も','juuyonsai mo yonjussai mo',{'14歳':'じゅうよんさい','40歳':'よんじゅっさい'}),
        ('仮想(ヴァーチャル)と現実の狭間で','VIRTUAL to genjitsu no hazama de',{'仮想':'ゔぁーちゃる','現実':'げんじつ','狭間':'はざま'}),
        ('縛ラレテアゲマセウ','shibararete agemashou',{'縛':'しば'}),
        ('歌って踊ろうハッピーバースデイ','utatte odorou HAPPY BIRTHDAY',{'歌':'うた','踊':'おど'}),
    ]
    for text,source,expected in examples:
        row=generate_line_ruby(tokenizer,text,source)
        actual={text[s['start']:s['start']+s['length']]:s['ruby'] for s in row['spans']}
        for base,reading in expected.items():
            if actual.get(base)!=reading:raise ValueError(f'注音不符：{text}；{base}，实际{actual}')
        if check_spans({'japanese':text,'spans':row['spans']}):raise ValueError('典型句仍缺汉字：'+text)
    for source in ['The sea approaches','chikazuku umi ga','umi ga chikazuku Ж']:
        row=generate_line_ruby(tokenizer,'海が近づく',source)
        if row['spans']:raise ValueError('翻译、逆序或未知文字被错误放行：'+source)
    if generate_line_ruby(tokenizer,'時間','TIME')['spans']:raise ValueError('英文翻译被当作汉字唱法')
    reference=generate_line_ruby(tokenizer,'握ってるんだ ずっとずっと','zutto zutto')
    if not reference['alignment'].get('reference_spans'):raise ValueError('来源缺词的参考读音未明确标记')
    print(f'缺标恢复验证通过：{len(examples)}个真实句、翻译/逆序/未知文字拒绝及参考来源区分。')
    return 0


if __name__=='__main__':
    try:raise SystemExit(main())
    except ValueError as error:print('缺标恢复验证失败：'+str(error),file=sys.stderr);raise SystemExit(1)
