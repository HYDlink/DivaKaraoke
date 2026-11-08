"""在整句匹配失败时，以来源确认的单调词锚恢复局部注音。"""
from __future__ import annotations

import re
from types import SimpleNamespace
import unicodedata
from functools import lru_cache
import furigana_alignment as strict


# 这些是源词的明确外来语转写，只有正文/来源边界同时成立时使用。
EXTRA_LOANS = {
    'scene':('shiin',),'story':('sutoorii',),'nurse':('naasu',),'call':('kooru',),
    'virtual':('vaacharu','baacharu'),'id':('ido',),'idea':('idea',),'ego':('ego',),
    'canvas':('kyanbasu','kyanpasu'),'seraph':('serafu',),'fairy':('fearii',),'tale':('teiru',),
    'knight':('naito',),'concerto':('koncheruto',),'takt':('takuto',),'harmony':('haamonii',),
    'classical':('kurashikaru',),'score':('sukoa',),'play':('purei',),'rhapsody':('rapusodii',),
    'grey':('gurei',),'rave':('reivu','reibu'),'vip':('bippu',),'hyper':('haipaa',),
    'response':('resuponsu',),'area':('eria',),'cocytus':('kokyutosu','kokyuutosu'),'rosario':('rozario',),
    'sequence':('shiikensu',),'gauge':('geeji',),'button':('botan',),'hold':('hoorudo',),
    'battle':('batoru',),'pet':('petto',),'paris':('pari',),'cinema':('shinema',),
    'chat':('sha',),'noir':('nowaaru',),'guilty':('giruthii',),'life':('raifu',),
    'mille':('miru',),'feuille':('fiiyu','fiiu','foiyu'),'synchro':('shinkuro',),'forty':('foothii',),
    'panic':('panikku',), 'party':('paathii','paathi'),'city':('shithi','sithi'), 'i':('ai',),'know':('nou',), 'maid':('meido',), 'archive':('aakaibu',),'margin':('maajin',),'size':('saizu',),'vinyl':('biniiru',),
    'schizophrenia':('sukizofurenia',),'gradation':('guradeeshon',),'thunderstorm':('sandaasutoomu',),
    'birthday':('baasudei',),'misery':('mizarii',),'come':('kamu','kam'),'on':('on',),
    'melody':('merodi','merodii'),'memory':('memori',),'pastel':('pasuteru',),
}



def recovery_kana_pattern(text: str, particles: set[int], start: int) -> str:
    """仅在恢复路径兼容正文省略的进行体假名，候选仍须完整匹配来源。"""
    variants = {text}
    for short,full in [('てる','ている'),('でる','でいる'),('てた','ていた'),('でた','でいた')]:
        variants |= {value.replace(short,full) for value in list(variants) if short in value}
    return '(?:'+'|'.join(strict.kana_pattern(v,particles,start) for v in sorted(variants))+')'


def annotation_tokens(text: str, tokens: list, spans_for_token: object, source: str) -> list:
    """将原文括号/引号中的显式读音合成一次消费的虚拟词，保留原始字符索引。"""
    pattern = re.compile('(?P<base>(?:[A-Za-z]+|['+strict.KANJI+r']+)(?:\s*-\s*['+strict.KANJI+r']+\s*-)?(?:[ぁ-ゖ]+)?)\s*(?P<opening>[（(「【［\[])\s*(?P<reading>['+strict.KANJI+r'ぁ-ゖァ-ヺーA-Z]+)\s*[）)」】］\]]')
    declarations = []
    dash = re.compile('『(?P<base>['+strict.KANJI+r'ぁ-ゖ]+)』-{2,}(?P<reading>['+strict.KANJI+r'ぁ-ゖ]+)-{2,}')
    for match in list(pattern.finditer(text))+list(dash.finditer(text)):
        if match['base']==match['reading'] or match['reading']=='笑':continue
        if match.groupdict().get('opening')=='「' and not re.fullmatch('['+strict.KANJI+']+',match['base']):continue
        if re.fullmatch('[A-Za-z]+',match['base']) and not strict.KANJI_RE.search(match['reading']):continue
        inside = [t for t in tokens if match.start('reading')<=t.start and t.start+len(t.surface)<=match.end('reading')]
        reading = ''.join(t.reading for t in inside) if inside else strict.hira(match['reading'])
        if re.fullmatch('[A-Z]+',match['reading']):
            declared = {**strict.LOAN_ALIASES,**EXTRA_LOANS}.get(match['reading'].lower(),())
            if declared:reading = strict.strict_romaji(declared[0])
        if not re.fullmatch('[ぁ-ゖー]+',reading):continue
        if strict.KANJI_RE.search(match['reading']) and re.fullmatch('[ぁ-ゖー]+',reading):
            base_reading = ''.join(t.reading for t in tokens if match.start('base')<=t.start and t.start+len(t.surface)<=match.end('base'))
            if re.fullmatch('[ぁ-ゖー]+',base_reading) and re.search(strict.kana_pattern(base_reading,set(),0),source) and not re.search(strict.kana_pattern(reading,set(),0),source):
                continue
        # 前置「名词の名词」作为一个明示组；不扩大到前面的完整动词句。
        begin = match.start()
        prior = re.search('['+strict.KANJI+'][ぁ-ゖ'+strict.KANJI+']*[のと]$',text[:begin])
        if prior:
            prefix_reading = ''.join(t.reading for t in tokens if prior.start()<=t.start and t.start+len(t.surface)<=begin)
            # 前置短语在来源中独立出现时，不把它错误并入后面的组读音。
            if not (re.fullmatch('[ぁ-ゖー]+',prefix_reading) and re.search(strict.kana_pattern(prefix_reading,set(),0),source)):
                begin = prior.start()
        spans = [{'start':begin,'length':match.end('base')-begin,'ruby':reading}] if strict.KANJI_RE.search(text[begin:match.end('base')]) else []
        # 注释自身若仍含汉字，用同一条来源证据标注，唱法只消费一次。
        if strict.KANJI_RE.search(match['reading']):
            for t in inside:
                spans.extend(spans_for_token(t))
        declarations.append(SimpleNamespace(surface=text[begin:match.end()],start=begin,reading=reading,part_of_speech='',explicit_spans=spans))
    # 数字和计数词以完整词组读音确认，避免只给「日」硬塞整个nanoka。
    days = {1:'ついたち',2:'ふつか',3:'みっか',4:'よっか',5:'いつか',6:'むいか',7:'なのか',8:'ようか',9:'ここのか',10:'とおか',14:'じゅうよっか',20:'はつか',24:'にじゅうよっか'}
    for match in re.finditer(r'(?P<number>[0-9０-９]+)(?P<counter>年目|年後|人|日|月|時|歳|分|点)',text):
        value = int(unicodedata.normalize('NFKC',match['number']))
        counter = match['counter']
        for numeral in sorted(strict.number_readings(value),key=lambda v:("shichi" in v or "shi" in v or v.endswith("ku"),v)):
            kana = strict.strict_romaji(numeral)
            if not kana:continue
            ending = {'年目':'ねんめ','年後':'ねんご','人':'にん','日':'にち','月':'がつ','時':'じ','歳':'さい','分':'ふん','点':'てん'}[counter]
            reading = kana+ending
            if counter=='日' and value in days:reading = days[value]
            if counter=='時' and value in {4,7,9}:reading = {4:'よじ',7:'しちじ',9:'くじ'}[value]
            if counter=='人' and value in {1,2}:reading = {1:'ひとり',2:'ふたり'}[value]
            if value%10 in {1,6,8} and counter in {'分','点'}:
                reading = kana[:-1]+'っ'+{'分':'ぷん','点':'てん'}[counter]
            if value%10==0 and counter in {'分','歳','点'}:reading = kana[:-1]+'っ'+{'分':'ぷん','歳':'さい','点':'てん'}[counter]
            # 同一计数词仅保留一份，来源长音变体由下游完整匹配决定。
            if any(t.start==match.start() and t.surface==match.group() for t in declarations):continue
            declarations.append(SimpleNamespace(surface=match.group(),start=match.start(),reading=reading,part_of_speech='',explicit_spans=[{'start':match.start(),'length':len(match.group()),'ruby':reading}]))
    result = [t for t in tokens if not any(t.start<d.start+len(d.surface) and t.start+len(t.surface)>d.start for d in declarations)]
    return sorted(result+declarations,key=lambda token:token.start)




def historical_shadow(text: str) -> tuple[str,list[int]]:
    """仅在来源仍完整吻合时尝试旧假名表记，保持汉字的原文位置映射。"""
    shadow,positions = strict.hira(text),list(range(len(text)))
    rules = [(r'(?<=['+strict.KANJI+'])ひ','い'),(r'(?<=['+strict.KANJI+'])へ','え'),('ませう','ましょう'),('あはれ','あわれ')]
    for pattern,replacement in rules:
        output,indices,cursor = [],[],0
        for match in re.finditer(pattern,shadow):
            output.append(shadow[cursor:match.start()]);indices.extend(positions[cursor:match.start()])
            output.append(replacement)
            indices.extend(positions[min(match.start()+i,match.end()-1)] for i in range(len(replacement)))
            cursor = match.end()
        output.append(shadow[cursor:]);indices.extend(positions[cursor:])
        shadow,positions = ''.join(output),indices
    return shadow,positions


def local_source_recovery(text: str, romaji: str, tokens: list, spans_for_token: object) -> dict:
    """只发布所有最优单调匹配共同确认的词锚，保留未消费来源与未确认词。"""
    # 只有正文与来源共享的非发声颜文字才可排除；未知外文字母仍拒绝。
    normalized_romaji = re.sub(r'\([^()]*[^\x00-\x7f][^()]*\)',
        lambda m:' ' if m.group() in text and not strict.KANJI_RE.search(m.group()) else m.group(),romaji)
    # 源资料中角色名常用内部大写标记；仅规范这两个明确的姓名表记。
    normalized_romaji = normalized_romaji.replace('LEN','ren').replace('LUKA','ruka') if re.search(r'[a-z](?:LEN|LUKA)',normalized_romaji) else normalized_romaji
    normalized_romaji = re.sub(r'([A-Z]{2,})(?=[a-z])',r'\1 ',normalized_romaji)
    source, boundaries, uppercase, words = strict.normalize_source(normalized_romaji)
    if not source or len(source)>800 or len(tokens)>200:
        return {'status':'unmatched','spans':[], 'reason':'局部恢复缺少可支持的来源或超过资源边界'}
    for left,right,a,b in words:
        if normalized_romaji[a:b]=='I':uppercase[left]=(right,'I')
    original_tokens = tokens
    tokens = annotation_tokens(text,tokens,spans_for_token,source)
    candidates = []
    loans = {**strict.LOAN_ALIASES,**EXTRA_LOANS}
    # 一个词必须从来源词界开始，或由其正文固定假名前缀完整证明词内起点。
    for token_index,token in enumerate(tokens):
        base = token.surface
        kanji = bool(strict.KANJI_RE.search(base))
        explicit = getattr(token,'explicit_spans',None)
        spans = explicit or (spans_for_token(token) if kanji and re.fullmatch('[ぁ-ゖー]+',token.reading) else [])
        if kanji and not spans:
            candidates.append([])
            continue
        if re.fullmatch('[ぁ-ゖー]+',token.reading):
            pos = {0} if token.part_of_speech=='助詞' else set()
            pattern = recovery_kana_pattern(token.reading,pos,0)
            if base.endswith('は'):
                pattern = '(?:'+pattern+'|'+strict.kana_pattern(token.reading[:-1]+'わ',set(),0)+')'
            if explicit and any(char.isdigit() for char in base) and 'じゅう' in token.reading:
                pattern = '(?:'+pattern+'|'+strict.kana_pattern(token.reading.replace('じゅう','じゅ'),set(),0)+')'
        elif re.fullmatch('[A-Za-z]+',base):
            # 已知拟声词表记差异仅作用于正文英文，不作用于汉字读音。
            aliases = {'ticktack':'ticktock'}
            pattern = '(?:'+re.escape(base.lower())+'|'+re.escape(aliases.get(base.lower(),base.lower()))+')'
        else:
            candidates.append([])
            continue
        expression = re.compile(pattern)
        following = re.match(r'\s*([ぁ-ゖー]+)',text[token.start+len(base):])
        suffix = re.compile(recovery_kana_pattern(following.group(1),set(),0)) if following else None
        preceding = re.search(r'([ぁ-ゖー]+)\s*$',text[:token.start])
        prefix = re.compile(strict.kana_pattern(preceding.group(1),set(),0)) if preceding else None
        # 词典分词不等于来源分词：科学/者可能对应同一个kagakusha源词。
        suffixes = [suffix] if suffix else []
        prefixes = [prefix] if prefix else []
        for direction,patterns in ((1,suffixes),(-1,prefixes)):
            reading_context = ''
            edge = token.start+len(base) if direction==1 else token.start
            for distance in range(1,5):
                j = token_index+direction*distance
                if not 0<=j<len(tokens):break
                adjacent = tokens[j]
                if not re.fullmatch('[ぁ-ゖー]+',adjacent.reading):break
                if (direction==1 and adjacent.start!=edge) or (direction==-1 and adjacent.start+len(adjacent.surface)!=edge):break
                reading_context = reading_context+adjacent.reading if direction==1 else adjacent.reading+reading_context
                edge = adjacent.start+len(adjacent.surface) if direction==1 else adjacent.start
                patterns.append(re.compile(recovery_kana_pattern(reading_context,set(),0)))
        options = []
        for begin in range(len(source)):
            if kanji and begin not in boundaries:
                if not any(pattern.fullmatch(source[left:begin]) for pattern in prefixes for left in boundaries if left<begin):
                    continue
            # 大写英文不能被词典参考当作日语音节消费。
            if not explicit and not re.fullmatch('[A-Za-z]+',base) and any(a<=begin<b for a,(b,_) in uppercase.items()):
                continue
            for end in range(begin+1,min(len(source),begin+max(48,len(token.reading)*5))+1):
                if not expression.fullmatch(source[begin:end]):
                    continue
                if kanji and end not in boundaries:
                    if not any(pattern.fullmatch(source[end:boundary]) for pattern in suffixes for boundary in boundaries if end<boundary<=end+80):
                        continue
                if not explicit and not re.fullmatch('[A-Za-z]+',base) and any(begin<a<end for a in uppercase):
                    continue
                options.append((begin,end,tuple((s['start'],s['length'],s['ruby']) for s in spans)))
        # 显式读音/片假名可由多个英文源词组成，但必须逐音节核对表中声明。
        if explicit or not kanji:
            for word_index,(begin,_,_,_) in enumerate(words):
                variants = {''}
                for lo,end,_,_ in words[word_index:word_index+5]:
                    raw = source[lo:end]
                    values = loans.get(raw,()) if lo in uppercase else ()
                    if strict.strict_romaji(raw) is not None:values = (*values,raw)
                    if not values:break
                    variants = {a+b for a in variants for b in values}
                    if len(variants)>256:break
                    if any(expression.fullmatch(v) for v in variants):
                        options.append((begin,end,tuple((s['start'],s['length'],s['ruby']) for s in spans)))
        candidates.append(list(set(options)))
    # 有唯一来源位置的汉字锚若发生逆序，整行属于冲突；不能择一局部放行。
    strong = []
    for choices in candidates:
        anchored = {(a,b) for a,b,spans in choices if spans}
        if len(anchored)==1:strong.append(next(iter(anchored)))
    if any(a[0]>b[0] for a,b in zip(strong,strong[1:])):
        return {'status':'unmatched','spans':[], 'reason':'来源中已确认汉字词序与正文冲突，未发布交叉匹配'}
    edges = {}
    states = 0
    exhausted = False

    @lru_cache(maxsize=None)
    def solve(index: int, cursor: int) -> tuple[int,int]:
        """最大化有来源证明的汉字和正文锚覆盖，保留每条并列最优边。"""
        nonlocal states,exhausted
        states += 1
        if states>40000:
            exhausted = True
            return (-1000000,-1000000)
        if index==len(tokens):
            return (0,0)
        best = solve(index+1,cursor)
        accepted = [(cursor,None)]
        for begin,end,spans in candidates[index]:
            if begin<cursor:
                continue
            tail = solve(index+1,end)
            # 已消费来源证据中的汉字数为首要目标，固定假名上下文为次要目标。
            score = (tail[0]+len(tokens[index].surface),tail[1]+sum(length for _,length,_ in spans))
            if score>best:
                best,accepted = score,[(end,(begin,end,spans))]
            elif score==best:
                accepted.append((end,(begin,end,spans)))
        edges[(index,cursor)] = accepted
        return best

    solve(0,0)
    if exhausted:
        solve.cache_clear()
        return {'status':'unmatched','spans':[], 'reason':'局部恢复搜索达到资源上限，未发布中途结果'}
    possibilities = [set() for _ in tokens]
    cursors = {0}
    for index in range(len(tokens)):
        following = set()
        for cursor in cursors:
            for end,choice in edges.get((index,cursor),[]):
                possibilities[index].add(choice)
                following.add(end)
        cursors = following
    solve.cache_clear()
    published = []
    anchors = []
    reading_only = []
    for token,choices in zip(tokens,possibilities):
        if not choices or None in choices:
            continue
        readings = {choice[2] for choice in choices}
        if len(readings)!=1:
            continue
        begin,end,spans = min(choices)
        # 同读音但来源位置不唯一时可以标读音，不能伪造唯一边界去恢复邻词。
        if len(choices)>1:
            if spans:
                published.extend({'start':a,'length':n,'ruby':r} for a,n,r in spans)
                reading_only.append({'text':token.surface,'start':token.start,'length':len(token.surface),
                                     'source_ranges':[(a,b) for a,b,_ in sorted(choices)],'spans':[{'start':a,'length':n,'ruby':r} for a,n,r in spans],
                                     'evidence':'所有最优路径的注音相同，来源位置歧义保留'})
            continue
        if spans:
            published.extend({'start':a,'length':n,'ruby':r} for a,n,r in spans)
        anchors.append({'text':token.surface,'start':token.start,'length':len(token.surface),
                        'source_start':begin,'source_end':end,'source_fragment':source[begin:end],'reading':token.reading,'spans':[{'start':a,'length':n,'ruby':r} for a,n,r in spans],
                        'evidence':'词典候选经来源音节与词界独立核对' if spans else '固定正文锚'})
    # 两个已确认锚之间只剩日文时，再用完整来源约束恢复特殊读法；不跳过源音节。
    sentinels = [{'start':0,'length':0,'source_start':0,'source_end':0}]+anchors+[{
        'start':len(text),'length':0,'source_start':len(source),'source_end':len(source)}]
    added = []
    references = []
    for left,right in zip(sentinels,sentinels[1:]):
        a,b = left['start']+left['length'],right['start']
        c,d = left['source_end'],right['source_start']
        fragment = text[a:b]
        if not strict.KANJI_RE.search(fragment) or not re.fullmatch('['+strict.KANJI+r'ぁ-ゖァ-ヺー\s、。！？!?「」『』（）()]+',fragment):
            continue
        if c==d and anchors:
            # 只有相邻确定锚证明该正文区段在来源中完全缺失，才提供明确标记的阅读参考。
            for token in tokens:
                if a<=token.start and token.start+len(token.surface)<=b and re.fullmatch('[ぁ-ゖー]+',token.reading):
                    for span in spans_for_token(token):
                        added.append(span)
                        references.append({**span,'basis':'来源在相邻确定锚间缺词；词典阅读参考，唱法尚未核对'})
            continue
        if not anchors and not (len(re.findall('[ぁ-ゖァ-ヺ]',fragment))>=2 and all(source[lo:hi].islower() and strict.strict_romaji(source[lo:hi]) is not None and lo not in uppercase for lo,hi,_,_ in words)):continue
        original_words = []
        alternative_words = []
        for lo,hi,_,_ in words:
            x,y = max(c,lo),min(d,hi)
            if x<y:
                raw_word = uppercase[lo][1] if lo in uppercase else source[lo:hi]
                piece = raw_word[x-lo:y-lo]
                original_words.append(piece)
                alternatives = loans.get(piece.lower(),()) if piece.isupper() else ()
                alternative_words.append(tuple(alternatives[:1]) if alternatives else (piece,))
        # 缺省只接受来源原词；有明确外来语转写时保留所有转写分支。
        combinations = [()]
        for alternatives in alternative_words:
            combinations = [(*prefix,value) for prefix in combinations for value in alternatives]
            if len(combinations)>64:
                combinations = []
                break
        hints = []
        for token in tokens:
            for span in getattr(token,'explicit_spans',None) or spans_for_token(token):
                if a<=span['start'] and span['start']+span['length']<=b and re.fullmatch('[ぁ-ゖー]+',span['ruby']):
                    hints.append({**span,'start':span['start']-a})
        quoted = re.fullmatch(r'\s*『(?P<body>['+strict.KANJI+r'ぁ-ゖ]+)』\s*',fragment)
        if quoted and c<d:
            decoded = [strict.strict_romaji(word) for word in original_words]
            if all(decoded):
                span = {'start':a+quoted.start('body'),'length':len(quoted['body']),'ruby':''.join(decoded)}
                added.append(span)
                anchors.append({'text':fragment,'start':a,'length':b-a,'source_start':c,'source_end':d,
                                'source_fragment':source[c:d],'spans':[span],
                                'evidence':'相邻确定锚夹定的引号整段组读音；不推定逐字切分'})
                continue
        local_answers = []
        shadows = [(fragment,list(range(len(fragment))))]
        shadow,positions = historical_shadow(fragment)
        if shadow!=fragment:shadows.append((shadow,positions))
        for variant in combinations:
            clipped = ' '.join(variant)
            for shadow,positions in shadows:
                local = strict.align_lyric_reading(shadow,clipped,hints if shadow==fragment else [],{i for i,c in enumerate(shadow) if c=='を'})
                if local['status'] in {'aligned','ambiguous'}:
                    local['original_body'] = fragment
                    local['normalized_body'] = shadow
                    local['spans'] = [{**span,'start':positions[span['start']],
                                       'length':positions[span['start']+span['length']-1]+1-positions[span['start']]}
                                      for span in local['spans']]
                    local_answers.append(local)
        if not local_answers:continue
        best_score = min(tuple(answer['score']) for answer in local_answers)
        local_answers = [answer for answer in local_answers if tuple(answer['score'])==best_score]
        common = set.intersection(*(set((span['start'],span['length'],span['ruby']) for span in answer['spans']) for answer in local_answers))
        for start,length,ruby in sorted(common):
            added.append({'start':start+a,'length':length,'ruby':ruby})
        if common:
            anchors.append({'text':fragment,'start':a,'length':b-a,'source_start':c,'source_end':d,
                            'source_fragment':source[c:d],'evidence':'相邻可信锚之间完整对齐','alignments':local_answers})
    # 与来源lol对应的（笑）是非演唱旁注，阅读辅助不得记成唱法确认。
    if '(lol)' in romaji.lower():
        for match in re.finditer(r'[（(](笑)[）)]',text):
            for token in tokens:
                if token.start==match.start(1) and re.fullmatch('[ぁ-ゖー]+',token.reading):
                    for span in spans_for_token(token):
                        span = {**span,'ruby':'わらい'}
                        added.append(span);references.append({**span,'basis':'非演唱旁注（笑）的固定阅读参考'})
    # 主词已有来源确认时，括内不同读法作为字面阅读注释，不能替换主词唱法。
    covered = {i for span in published+added for i in range(span['start'],span['start']+span['length'])}
    for match in re.finditer('(?P<base>['+strict.KANJI+']+)[（(](?P<note>['+strict.KANJI+']+)[）)]',text):
        if not set(range(match.start('base'),match.end('base')))<=covered:continue
        for token in original_tokens:
            if match.start('note')<=token.start and token.start+len(token.surface)<=match.end('note'):
                for span in spans_for_token(token):
                    if not set(range(span['start'],span['start']+span['length']))&covered:
                        added.append(span);references.append({**span,'basis':'主词来源已确认；括内不同表记的字面阅读参考'})
    published.extend(added)
    published.sort(key=lambda s:s['start'])
    return {'status':'partial' if published else 'unmatched','spans':published,'anchors':anchors,'reading_only_anchors':reading_only,'reference_spans':references,'source_original':romaji,'source_for_alignment':normalized_romaji,
            'source_normalized':source,'source_length':len(source), 'states':states,
            'reason':'来源存在局部不兼容；仅发布所有最优单调匹配共同确认的词锚',
            'unresolved_tokens':[t.surface for t,c in zip(tokens,possibilities) if None in c or len(c)!=1]}


def merge_confirmed_spans(previous: list, proposed: list) -> list:
    """保留原读音；仅允许相同读音的完整词组扩大底字范围，禁止覆盖改读。"""
    expanded = [new for new in proposed if any(new['start']<=old['start'] and old['start']+old['length']<=new['start']+new['length']
                and new['ruby']==old['ruby'] and new['length']>old['length'] for old in previous)]
    retained = [old for old in previous if not any(new['start']<=old['start'] and old['start']+old['length']<=new['start']+new['length']
                and new['ruby']==old['ruby'] for new in expanded)]
    additions = [new for new in proposed if not any(new['start']<old['start']+old['length'] and old['start']<new['start']+new['length'] for old in retained)]
    unique = {(s['start'],s['length'],s['ruby']):s for s in retained+additions}
    return [unique[key] for key in sorted(unique)]
