"""A atualização que muda o que vem junto: quem roda é o instalador, em silêncio."""
import sys; sys.argv[1:]=sys.argv[1:]
src=open(__file__.replace('cheia','atualiza'),encoding='utf-8').read().split("start(); s,t=wait")[0]; exec(src)
modo=os.environ.get('MODO','')
start(); s,t=wait(lambda s:True); print('abriu a',s['app'],'; desinstalador na pasta:',(here/'Desinstalar.exe').exists())
time.sleep(1); publish('1.2.0'); r=api('/api/update',{'check':True},120); print('publiquei a 1.2.0, com outra base:',r['state'],r['error'],'; ao lado:',side())
t0=time.time(); api('/api/update',{'go':True}); s,t=wait(lambda s:s['app']=='1.2.0',120); print('virou',s['app'],'em',round(time.time()-t0,1),'s; aviso:',up(s)['note'])
time.sleep(4); print('ao lado:',side(),'; base nova:',(here/'runtime'/'base.txt').read_text(),'; desinstalador na pasta:',(here/'Desinstalar.exe').exists()); print('procura de novo:',api('/api/update',{'check':True},40)['state']); api('/api/quit',{}); time.sleep(3); print('FIM')
