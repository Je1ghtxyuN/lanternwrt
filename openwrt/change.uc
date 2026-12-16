// Keep transactions scoped to one package. Only rpcd is allowed to commit or roll back.
const resources = {
    interface:['network','interface','device proto ipaddr ip6addr gateway ip6gw dns username password'],
    wifi:['wireless','wifi-iface','ssid disabled key'],
    dhcp:['dhcp','dhcp','start limit leasetime ignore'],
    dns:['dhcp','dnsmasq','server'],
    reservation:['dhcp','host','ip mac name'],
    forward:['firewall','redirect','name src dest proto src_dport dest_port dest_ip enabled'],
    route:['network','route','interface target gateway metric']
};
function isname(v) { return type(v)=='string' && !!match(v,/^[a-zA-Z0-9_]{1,64}$/); }
function ip(v, size, prefix) {
    if (type(v)!='string') invalid();
    let a=split(v,'/'), raw=iptoarr(a[0]);
    if (!raw || (size && length(raw)!=size)) invalid();
    if (prefix) {
        if (length(a)!=2 || !match(a[1],/^\d{1,3}$/) || int(a[1],10)>length(raw)*8) invalid();
    } else if (length(a)!=1) invalid();
    return length(raw);
}
function port_range(v) {
    if (type(v)!='string' || !match(v,/^[0-9]{1,5}(-[0-9]{1,5})?$/)) invalid();
    let pair=split(v,'-'), a=int(pair[0],10), b=int(pair[1] ?? pair[0],10);
    if (!(a>=1 && b>=a && b<=65535)) invalid();
}
function prepare(req) {
    const r=req.resource, vals=req.values, adding=req.id==null, remove=req.remove===true;
    if (!isname(r) || !(r in resources) || type(vals)!='object' || (!adding && !isname(req.id))) invalid();
    let spec=resources[r], pkg=spec[0], kind=spec[1], permitted=split(spec[2],' ');
    let current=adding?{}:uci.get_all(pkg,req.id);
    if (!current || (!adding && !(current['.type']==kind || (r=='route' && current['.type']=='route6')))) invalid();
    if ((remove || adding) && index(['reservation','route','forward'],r)<0) invalid();
    if (r=='forward' && !adding && current.target!='DNAT') invalid();
    if (remove) {
        if (adding || length(keys(vals))) invalid();
        return {pkg, remove, section:req.id};
    }
    if (!length(keys(vals))) invalid();
    let data={}, del=[], selected={...current,...vals};
    for (let k,v in vals) {
        if (index(permitted,k)<0 || type(v)!='string' || length(v)>2048 || match(v,/[[:cntrl:]]/)) invalid();
        if ((k=='ignore'||k=='enabled'||k=='disabled') && index(['0','1'],v)<0) invalid();
        if (k=='ipaddr' || k=='ip6addr' || k=='dns' || k=='server') {
            let items=trim(v)?split(trim(v),/\s+/):[];
            for (let x in items) ip(x,k=='ipaddr'?4:k=='ip6addr'?16:0,k=='ipaddr'||k=='ip6addr');
            if (length(items)) data[k]=items;
            else push(del,k);
            if (k=='ipaddr' && current.netmask) push(del,'netmask');
        } else if (v=='' && index(['gateway','ip6gw','name'],k)>=0) push(del,k);
        else if (!length(v)) invalid();
        else data[k]=v;
    }
    if (r=='interface') {
        if (req.id=='loopback' || current.device=='lo' || selected.device=='lo' ||
            index(['static','dhcp','dhcpv6','pppoe'],selected.proto)<0) invalid();
        if (data.device && !match(data.device,/^[A-Za-z0-9_@.:\-]{1,64}$/)) invalid();
        if (selected.proto=='static') {
            if (!selected.ipaddr && !selected.ip6addr) invalid();
            if (data.gateway) ip(data.gateway,4);
            if (data.ip6gw) ip(data.ip6gw,16);
        } else if ('ipaddr' in vals || 'ip6addr' in vals || 'gateway' in vals || 'ip6gw' in vals) invalid();
        if (selected.proto=='pppoe' && current.proto!='pppoe' && (!data.username || !data.password)) invalid();
        if ((data.username || data.password) && selected.proto!='pppoe') invalid();
    } else if (r=='wifi') {
        if (current.mode!='ap' || length(data.ssid ?? '')>32) invalid();
        if (data.key && (index(['psk','psk2','psk-mixed','sae','sae-mixed'],split(current.encryption ?? '','+')[0])<0 ||
            length(data.key)<8 || (length(data.key)>63 && !match(data.key,/^[0-9a-fA-F]{64}$/)))) invalid();
    } else if (r=='dhcp') {
        for (let k in ['start','limit']) if (data[k] && (!match(data[k],/^\d{1,5}$/) || int(data[k],10)<1 || int(data[k],10)>65535)) invalid();
        if (data.leasetime && !match(data.leasetime,/^([1-9][0-9]{0,5}[smhdw]?|infinite)$/)) invalid();
    } else if (r=='reservation') {
        ip(selected.ip,4);
        let mac=type(selected.mac)=='array'?join(' ',selected.mac):selected.mac;
        if (type(mac)!='string' || !match(mac,/^[0-9a-fA-F][02468aAcCeE](:[0-9a-fA-F]{2}){5}$/) ||
            mac=='00:00:00:00:00:00' || (data.name && !match(data.name,/^[a-zA-Z0-9]([a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?$/))) invalid();
        data.mac=[lc(mac)];
        let duplicate=false;
        uci.foreach('dhcp','host',(entry)=>{
            if (entry['.name']!=req.id && (entry.ip==selected.ip || index(lc(sprintf('%J',entry.mac)),lc(mac))>=0)) duplicate=true;
        });
        if (duplicate) invalid();
    } else if (r=='forward') {
        let zones=[];
        uci.foreach('firewall','zone',(entry)=>{push(zones,entry.name);});
        if (index(zones,selected.src)<0 || index(zones,selected.dest)<0) invalid();
        if (index(['tcp','udp','tcp udp','udp tcp'],type(selected.proto)=='array'?join(' ',selected.proto):selected.proto)<0) invalid();
        port_range(selected.dest_port);port_range(selected.src_dport);ip(selected.dest_ip,4);
        if (adding) { data.target='DNAT'; data.family='ipv4'; }
    } else if (r=='route') {
        if (!isname(selected.interface) || uci.get('network',selected.interface)!='interface') invalid();
        let size=ip(selected.target,0,true);
        kind=size==4?'route':'route6';
        if (!adding && current['.type']!=kind) invalid();
        if (selected.gateway) ip(selected.gateway,size);
        if (data.metric && (!match(data.metric,/^\d{1,10}$/) || int(data.metric,10)>4294967295)) invalid();
        if (current.netmask && data.target) push(del,'netmask');
    }
    return {pkg,kind,adding,section:req.id,data,del};
}
const pending_path=root+'/pending';
function changes(action, req) {
    const lock=locked('write');
    let saved=read(pending_path,{}), remaining=(saved.until ?? 0)-time();
    if (action=='change') return {pending:remaining>0,remaining:remaining>0?remaining:0};
    if (action=='change/confirm' || action=='change/rollback') {
        if (remaining<=0) conflict();
        if (!fetch('uci',split(action,'/')[1],{ubus_rpc_session:saved.session})) unavailable();
        fs.unlink(pending_path);
        return {pending:false,remaining:0};
    }
    if (remaining>0) conflict();
    if (action=='wifi/apply') req.resource='wifi';
    let change=prepare(req);
    let session=fetch('session','create',{timeout:180})?.ubus_rpc_session;
    if (!session) unavailable();
    let auth={ubus_rpc_session:session};
    const args={...auth,config:change.pkg}, row={...args,section:change.section};
    function apply(method, obj) {
        let result=fetch('uci',method,obj);
        if (!result) { fetch('session','destroy',auth);unavailable(); }
        return result;
    }
    if (!fetch('session','grant',{...auth,scope:'uci',objects:[[change.pkg,'read'],[change.pkg,'write']]})) unavailable();
    if (change.remove) apply('delete',row);
    else if (change.adding) apply('add',{...args,name:'lantern_'+substr(session,0,12),type:change.kind,values:change.data});
    else {
        if (length(keys(change.data))) apply('set',{...row,values:change.data});
        if (length(change.del)) apply('delete',{...row,options:change.del});
    }
    if (!length(apply('changes',args).changes ?? [])) { fetch('session','destroy',auth);invalid(); }
    save(pending_path,{session,until:time()+58});
    if (!fetch('uci','apply',{...auth,rollback:true,timeout:60})) {
        fs.unlink(pending_path);
        fetch('session','destroy',auth);
        unavailable();
    }
    return {pending:true,remaining:58};
}
