from milestone3.member1.pipeline import Member1Pipeline

if __name__=='__main__':
    print('Member 1 demo (no Neo4j connection required)')
    p=Member1Pipeline(mode='rule')
    previous={}
    for q in ['How many podiums did Lewis Hamilton get in 2021?', 'And in 2020?', 'Who won the 2019 German Grand Prix?', 'What is the weather tomorrow?']:
        r=p.parse(q,previous)
        print('\nQUESTION:',q,'\nRESULT:',r)
        if r['status'] not in ('out_of_scope','clarify_intent'):
            previous={'intent':r['intent'],'metric':r.get('metric'),'entities':r['entities']}
