fs.mkdir(root,0700);
if (fs.lstat(root)?.type!='directory' || fs.lstat(root)?.uid!=0) denied();
if (!cgi) {
    if (ARGV[0]=='sample') {sample();exit(0);}
    if (ARGV[0]=='status') reply(status());
    exit(1);
}
const host=getenv('HTTP_HOST');
if (cgi!='POST' || !origin || !host || origin!=(is_https?'https://':'http://')+host ||
    getenv('CONTENT_TYPE')!='application/json') denied();
const size=int(getenv('CONTENT_LENGTH'));
if (size<=0 || size>4096) invalid();
let input;
try { input=json(fs.stdin.read(size)); } catch(e) { invalid(); }
if (type(input)!='object') invalid();
const path=substr(getenv('PATH_INFO') ?? '',1);
const cookie=match(getenv('HTTP_COOKIE') ?? '',/(^|;\s*)lw_native=([a-f0-9]{32})(;|$)/);
const token=cookie?.[2], auth={ubus_rpc_session:token};
const identity=token?fetch('session','get',auth)?.values:null;
const authorized=identity?.username=='root' && identity?.lantern===true;
if (path=='session') reply({loggedIn:authorized,connected:authorized,auth:true,demo:false});
if (path=='login') {
    const lock=locked('login'), attempts=filter(read(root+'/attempts',[]), ts=>ts>time()-60);
    if (length(attempts)>=8) conflict();
    if (type(input.password)!='string' || !length(input.password) || length(input.password)>512) denied();
    const sid=fetch('session','login',{username:'root',password:input.password,timeout:1800})?.ubus_rpc_session;
    if (!sid || !match(sid,/^[a-f0-9]{32}$/)) {
        push(attempts,time());save(root+'/attempts',attempts);denied();
    }
    if (!fetch('session','set',{ubus_rpc_session:sid,values:{lantern:true}})) unavailable();
    save(root+'/attempts',[]);
    reply({ok:true},null,sid);
}
if (!authorized) reply({error:'unauthorized'},'401 Unauthorized');
const writes=uci.get('lanternwrt','main','write')=='1';
if (path=='logout') {
    fetch('session','destroy',auth);
    reply({ok:true},null,'');
}
if (path=='status') {
    let data=status();
    data.monitor=monitoring(data.interfaces);
    data.writes=writes;
    reply(data);
}
if (path=='ping') reply({time:time()});
if (path=='history') reply(history(input));
if (path=='change') reply(changes(path,input));
if (!writes) denied();
if (path=='targets') reply(manage(input));
if (path=='diagnose') reply(diagnose(input));
if (index(['wifi/apply','change/apply','change/confirm','change/rollback'],path)>=0)
    reply(changes(path,input));
reply({error:'not_found'},'404 Not Found');
