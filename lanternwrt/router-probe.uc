// Only netifd's current gateways and resolvers. No target or command is read from SSH.
import { connect } from 'ubus';
import * as fs from 'fs';

const bus=connect();
function command(line) {
    const pipe=fs.popen(line+' 2>/dev/null','r');
    if (!pipe) return '';
    let result=pipe.read('all');
    pipe.close();
    return result??'';
}
function radio_metrics(dev) {
    let out={};
    if (!fs.access('/usr/sbin/iw') || type(dev)!='string' || !match(dev,/^[a-zA-Z0-9_.-]+$/)) return out;
    const survey=command('/usr/sbin/iw dev '+dev+' survey dump');
    const block=split(survey,'[in use]')[1];
    if (block) {
        const active=match(block,/channel active time:\s*(\d+)/);
        const busy=match(block,/channel busy time:\s*(\d+)/);
        if (active && busy) {out.active=int(active[1]);out.busy=int(busy[1]);}
    }
    const station=command('/usr/sbin/iw dev '+dev+' station dump');
    for (let key in ['retries','failed','packets']) {
        let total=0,found=false;
        for (let line in split(station,'\n')) {
            let m=match(line,/tx (retries|failed|packets):\s*(\d+)/);
            if (m && m[1]==key) {total+=int(m[2]);found=true;}
        }
        if (found) out[key]=total;
    }
    return out;
}
function router_metrics(skip) {
    let values={},radios={};
    let begin=clock(true);
    for (let entry in bus.call('network.interface','dump',{})?.interface ?? []) {
        if (!entry.up) continue;
        for (let kind in ['icmp','dns']) {
            let addrs=kind=='dns'?entry['dns-server']??[]:map(filter(entry.route??[],r=>r.mask==0),r=>r.nexthop);
            for (let ip in addrs) {
                if (type(ip)!='string'||!match(ip,/^[0-9A-Fa-f.:]+$/)||!iptoarr(ip)||
                  match(ip,/^(0\.|127\.|169\.254\.|::1$|::$|fe80:|ff)/i))continue;
                let key=kind+'-'+ip;
                if (index(skip,'router-'+key)>=0 || key in values || clock(true)[0]-begin[0]>6) continue;
                if (kind=='icmp') {
                    let ping=index(ip,':')>=0?'/bin/ping6':'/bin/ping';
                    if (!fs.access(ping)) continue;
                    let m=match(command(ping+' -n -W 2 -c 1 '+ip), /time[=<]([0-9.]+)/);
                    values[key]=m?+m[1]:null;
                } else if (fs.access('/usr/bin/nslookup')) {
                    let start=clock(true);
                    let rc=system(['/bin/sh','-c','exec /usr/bin/nslookup -type=NS . '+ip+' >/dev/null 2>&1'],2400);
                    let end=clock(true);
                    values[key]=rc==0?(end[0]-start[0])*1000+(end[1]-start[1])/1000000.0:null;
                }
            }
        }
    }
    for (let name,radio in bus.call('network.wireless','status',{}) ?? {})
        for (let w in radio.interfaces ?? [])
            if (w.section && w.ifname) radios[w.section]=radio_metrics(w.ifname);
    return {values,radios};
}
let skip=[];
let raw=fs.stdin.read(4096);
if (raw) try {skip=json(raw);} catch (e) {exit(2);}
if (type(skip)!='array') exit(2);
printf('%J\n',router_metrics(skip));
