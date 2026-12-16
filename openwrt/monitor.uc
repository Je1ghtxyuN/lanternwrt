// By default the entire history is kept on tmpfs. Only explicit mounts get archives.
const options_file='/etc/lanternwrt/targets.json';
const opts=read(options_file,{custom:[],disabled:[]});
const mount=uci.get('lanternwrt','monitor','mount');
const has_disk=type(mount)=='string' && !!match(mount,/^\/mnt\/[a-zA-Z0-9_-]+$/) &&
    index(fs.readfile('/proc/mounts') ?? '',' '+mount+' ')>=0;
const archive=has_disk?mount+'/lanternwrt':null;
function defaults(links) {
    let out=[], known={};
    for (let link in links) {
        if (!link.up) continue;
        for (let kind in ['icmp','dns']) {
            for (let address in (kind=='dns'?link.dns:link.gateways)) {
                if (type(address)!='string' || !iptoarr(address) ||
                    match(address,/^(0\.|127\.|169\.254\.|::1$|::$|fe80:|ff)/i)) continue;
                let id=kind+'-'+address;
                if (known[id] || length(out)>=4) continue;
                known[id]=true;
                push(out,{id,kind,label:link.name,address,auto:true,disabled:index(opts.disabled,id)>=0,port:kind=='dns'?53:0});
            }
        }
    }
    return out;
}
function monitoring(links) {
    return {
        period:10,source:'router',persistent:!!has_disk,trace:!!fs.access('/bin/traceroute'),
        wireless:read(root+'/wireless',{}),targets:[...defaults(links),...opts.custom],results:read(root+'/results',{}),
        kinds:['icmp','dns','tcp']
    };
}
function target(req, manual) {
    const address=req.address,kind=req.kind,port=kind=='tcp'?req.port:(kind=='dns'?53:0);
    if (type(address)!='string' || !match(address,/^[A-Fa-f0-9.:]+$/) || !iptoarr(address) ||
        match(address,/^(0\.|127\.|169\.254\.|::1$|::$|::ffff:|fe80:|ff)/i) ||
        type(kind)!='string' || !(manual && kind=='trace') && index(['icmp','tcp','dns'],kind)<0 ||
        type(req.label)!='string' || !length(req.label) || length(req.label)>128 ||
        type(port)!='int' || (kind=='tcp' && (port<1 || port>65535))) invalid();
    return {address,kind,port,label:req.label,id:kind+'-'+address+'-'+port};
}
function manage(req) {
    let lock=locked('targets');
    let changes=read(options_file,{custom:[],disabled:[]});
    opts.custom=changes.custom;
    opts.disabled=changes.disabled;
    if (req.action=='add') {
        let item=target(req.target,false);
        if (length(opts.custom)>=6 || index(map(opts.custom,x=>x.id),item.id)>=0) invalid();
        push(opts.custom,item);
    } else {
        let found=false;
        for (let x in monitoring(networks()).targets) {
            if (x.id!=req.id) continue;
            found=true;
            if (req.action=='toggle') {
                if (x.auto) {
                    if (x.disabled) opts.disabled=filter(opts.disabled,k=>k!=x.id);
                    else push(opts.disabled,x.id);
                } else x.disabled=!x.disabled;
            } else if (req.action=='remove' && !x.auto) opts.custom=filter(opts.custom,k=>k.id!=x.id);
            else invalid();
        }
        if (!found) invalid();
    }
    fs.mkdir('/etc/lanternwrt',0700);
    save(options_file,opts);
    return monitoring(networks());
}
function test(t) {
    let addr=t.address;
    if (!match(addr,/^[a-fA-F0-9:.]+$/) || !iptoarr(addr)) return null;
    if (t.kind=='icmp') {
        let prefix=index(addr,':')>=0?'ping6':'ping';
        let result=run(prefix+' -n -W 2 -c 1 '+addr);
        let m=match(result,/time[=<]([0-9.]+)/);
        return m?+m[1]:null;
    }
    let start=clock(true);
    // Both commands accept numeric addresses only. No user text is used as shell syntax.
    if (t.kind=='tcp' && (type(t.port)!='int'||t.port<1||t.port>65535)) return null;
    let cmd=t.kind=='dns'?'nslookup -type=NS . '+addr:'nc '+addr+' '+int(t.port);
    let rc=system(['/bin/sh','-c','exec '+cmd+' </dev/null >/dev/null 2>&1'],2500);
    let end=clock(true);
    return rc==0?((end[0]-start[0])*1000+(end[1]-start[1])/1000000.0):null;
}
function diagnose(req) {
    let lock=locked('diagnose'),item=target(req,true);
    if (item.kind=='trace') {
        let tool=index(item.address,':')>=0?'traceroute6':'traceroute';
        let trace=run(tool+' -n -q 1 -m 10 -w 1 '+item.address);
        return {trace:substr(trace,0,4096),failed:!trace};
    }
    let ms=test(item);
    return {ms,failed:ms==null};
}
function add(bucket,k,x) {
    if (!bucket[k]) {bucket[k]=[...x];return;}
    let old=bucket[k];
    if (x[1]) {
        if (!old[1] || old[2]>x[2]) old[2]=x[2];
        if (!old[1] || old[3]<x[3]) old[3]=x[3];
    }
    old[0]+=x[0];old[1]+=x[1];old[4]+=x[4];
}
function append(path, row) {
    let f=fs.open(path,'a',0600);
    if (!f) return;
    f.write(sprintf('%J\n',row));f.close();
}
function each(path, cb) {
    let f=fs.open(path,'r');
    if (!f) return;
    for (let line=f.read('line');line;line=f.read('line')) {
        let row;
        try { row=json(line); } catch(e) {continue;}
        if (type(row)=='array') cb(row);
    }
    f.close();
}
function blocks(dir, prefix, from, to, callback) {
    for (let file in sort(fs.lsdir(dir) ?? [])) {
        if (index(file,prefix)!=0) continue;
        let stamp=int(substr(file,length(prefix)));
        if (stamp>=from && stamp<=to) each(dir+'/'+file,callback);
    }
}
function history(req) {
    let span=req.range, wanted=req.keys;
    if (index([900,3600,86400,604800,2592000], span)<0 || (!has_disk && span>3600) ||
        type(wanted)!='array' || length(wanted)>30) invalid();
    let now=time(), start=now-span, points={}, events=[];
    let step=span<=3600?10:span==86400?300:span==604800?1800:7200;
    function record(row) {
        let ts=row[0], stats=row[1], notes=row[2];
        if (ts<start || ts>now) return;
        let key='t'+(ts-ts%step);
        points[key] ??= {};
        for (let k in wanted)
            if (stats[k]) add(points[key],k,stats[k]);
        for (let note in notes ?? []) push(events,note);
    }
    // While a raw block still exists in RAM, ignore its persistent summary.
    if (span>3600 && has_disk) blocks(archive,'day-',start-86400,now,row=>{
        if (!fs.access(root+'/block-'+row[0])) record(row);
    });
    blocks(root,'block-',start-300,now,record);
    return {
        points:map(sort(keys(points)),k=>[int(substr(k,1)),points[k]]),
        events:slice(reverse(events),0,100),persistent:!!has_disk,step
    };
}
function rollover(now, previous) {
    if (has_disk) {
        fs.mkdir(archive,0700);
        if (previous!=null && previous<now && fs.access(root+'/block-'+previous)) {
            let agg={}, events=[];
            each(root+'/block-'+previous,row=>{
                for (let k,v in row[1]) add(agg,k,v);
                for (let e in row[2] ?? []) push(events,e);
            });
            append(archive+'/day-'+(previous-previous%86400),[previous,agg,events]);
        }
        for (let file in fs.lsdir(archive) ?? [])
            if (match(file,/^day-\d+$/) && int(substr(file,4))<now-31*86400) fs.unlink(archive+'/'+file);
    }
    for (let name in fs.lsdir(root) ?? []) {
        if (!match(name,/^block-\d+$/)) continue;
        let ts=int(substr(name,6));
        if (ts>now || ts<now-3900) fs.unlink(root+'/'+name);
    }
}
function sample() {
    let lock=locked('sample');
    let now=time(), prev=read(root+'/last',{}), devices=counters(), cpu_now=cpu();
    let stats={}, events=[], failed=prev.failed ?? {}, results={}, links=networks(), states={};
    let elapsed=now-(prev.ts ?? 0);
    function put(k,v) {
        stats[k]=v==null?[0,0,null,null,1]:[v,1,v,v,0];
    }
    function watch(kind,name,bad) {
        let id=kind+':'+name;
        if (bad) {
            failed[id] ??= {since:now,count:0};
            failed[id].count++;
            if (failed[id].count==3) {failed[id].since=now;push(events,[now,kind,name,null]);}
        } else if (failed[id]) {
            if (failed[id].count>=3) push(events,[now,'recovered:'+kind,name,now-failed[id].since]);
            delete failed[id];
        }
    }
    for (let n in links) {
        states[n.name]=n.up;
        if (prev.states?.[n.name]!=null && n.up!=prev.states[n.name])
            push(events,[now,n.up?'recovered:link':'link',n.name,null]);
    }
    if (elapsed>0 && elapsed<60) {
        for (let name,pair in devices) {
            if (!prev.devices?.[name]) continue;
            for (let i in [0,1]) {
                let delta=pair[i]-prev.devices[name][i];
                if (delta<0) continue;
                let k=i?'tx':'rx';
                put(k+':'+name,delta*8/elapsed);
                put(k+'Bytes:'+name,delta);
            }
        }
        let total=0,idle=0;
        for (let i,v in cpu_now) {
            let delta=v-prev.cpu[i];
            total+=delta;
            if (i==3 || i==4) idle+=delta;
        }
        if (total>0) put('cpu',100.0*(total-idle)/total);
    }
    let cumulative={}, sampled={};
    let radios=fetch('network.wireless','status') ?? {};
    for (let id,radio in radios) for (let w in radio.interfaces ?? []) {
        if (!w.ifname || !w.section) continue;
        let info=fetch('iwinfo','info',{device:w.ifname});
        if (w.config?.mode=='sta' && info?.signal!=null) watch('signal',w.section,info.signal < -75);
        if (w.config?.mode!='sta') {
            for (let peer in fetch('iwinfo','assoclist',{device:w.ifname})?.results ?? []) {
                if (!peer.mac) continue;
                let mac=lc(peer.mac);
                if (peer.signal!=null) put('rssi:'+mac,peer.signal);
                for (let direction in ['rx','tx'])
                    if (peer[direction]?.rate>0) put('phy-'+direction+':'+mac,peer[direction].rate*1000);
            }
        }
        let current=radio_metrics(w.ifname), before=prev.radio?.[w.section] ?? {}, delta={};
        cumulative[w.section]=current;
        for (let k,v in current)
            if (before[k]!=null && v>=before[k]) delta[k]=v-before[k];
        if (delta.busy!=null && delta.active>0 && delta.busy<=delta.active) delta.busy=100.0*delta.busy/delta.active;
        else delete delta.busy;
        delete delta.active;
        sampled[w.section]=delta;
        for (let k,v in delta) put(k+':'+w.section,v);
        for (let key in ['signal','noise','bitrate'])
            if (info?.[key]!=null) put(key+':'+w.section,info[key]);
    }
    for (let t in monitoring(links).targets) {
        if (t.disabled) continue;
        let tool=t.kind=='tcp'?'/usr/bin/nc':t.kind=='dns'?'/usr/bin/nslookup':index(t.address,':')>=0?'/bin/ping6':'/bin/ping';
        if (!fs.access(tool)) {results[t.id]={unsupported:true};continue;}
        let ms=test(t);
        results[t.id]={ms,time:time()};
        put('probe:'+t.id,ms);
        watch('timeout',t.id,ms==null);
        if (ms!=null) watch('latency',t.id,ms>=150);
    }
    save(root+'/wireless',sampled);
    save(root+'/results',results);
    let block=now-now%300;
    append(root+'/block-'+block,[now,stats,events]);
    if (prev.block!=block) rollover(now,prev.block);
    save(root+'/last',{ts:now,devices,cpu:cpu_now,failed,states,block,radio:cumulative});
}
