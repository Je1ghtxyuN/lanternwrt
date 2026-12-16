#!/usr/bin/ucode
'use strict';
import * as fs from 'fs';
import { connect, error } from 'ubus';
import { cursor } from 'uci';

const bus = connect(), uci = cursor(), root = '/tmp/lanternwrt';
const cgi = getenv('REQUEST_METHOD');
const origin = getenv('HTTP_ORIGIN');
const is_https = getenv('HTTPS') == 'on' || getenv('HTTPS') == '1';
const allowed = {
    network:'name proto device type ports vlan vid interface target ipaddr ip6addr netmask gateway ip6gw dns metric',
    wireless:'device mode ssid encryption network disabled band channel htmode',
    dhcp:'interface start limit leasetime ignore dhcpv4 dhcpv6 ra mac ip name server',
    firewall:'name network input output forward masq src dest proto src_ip dest_ip src_dport dest_port target family enabled'
};
function reply(data, status, cookie) {
    if (cgi) {
        if (status) printf('Status: %s\r\n', status);
        if (cookie != null)
            printf('Set-Cookie: lw_native=%s; Path=/cgi-bin/lantern; HttpOnly; SameSite=Strict%s%s\r\n',
                cookie, is_https ? '; Secure' : '', cookie ? '' : '; Max-Age=0');
        print('Content-Type: application/json\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\n\r\n');
    }
    printf('%J\n', data);
    exit(0);
}
function invalid() { reply({error:'invalid_config'}, '400 Bad Request'); }
function denied() { reply({error:'forbidden'}, '403 Forbidden'); }
function unavailable() { reply({error:'router_unavailable'}, '502 Bad Gateway'); }
function conflict() { reply({error:'pending_conflict'}, '409 Conflict'); }
function read(path, fallback) {
    const raw = fs.readfile(path);
    if (raw) try { return json(raw); } catch (e) {}
    return fallback;
}
function save(path, obj) {
    let from = path + '.new';
    let tmp = fs.open(from, 'w', 0600);
    if (!tmp) unavailable();

    tmp.write(sprintf('%J', obj));
    tmp.close();
    if (!fs.rename(from, path)) unavailable();
}
function locked(name) {
    let lock = fs.open(root + '/' + name + '.lock', 'a', 0600);
    if (!lock || !lock.lock('xn')) conflict();
    return lock;
}
function fetch(object, method, args) {
    let result = bus.call(object, method, args ?? {});
    if (error(true)) return null;
    return result ?? {};
}
function select(obj, fields) {
    let out = {};
    for (let k in split(fields, ' '))
        if (obj && k in obj) out[k] = obj[k];
    return out;
}
function run(command) {
    let f = fs.popen(command + ' 2>/dev/null', 'r');
    if (!f) return '';
    let content = f.read('all');
    f.close();
    return trim(content ?? '');
}
function lines(raw) { return raw ? split(trim(raw), /\n+/) : []; }
function configs() {
    let out = {};
    for (let pkg in keys(allowed)) {
        let rows = [];
        uci.foreach(pkg, null, (s) => {
            let row = select(s,allowed[pkg]);
            if ('type' in row) row.deviceType = row.type;
            row.id = s['.name'];
            row.type = s['.type'];
            push(rows,row);
        });
        out[pkg] = rows;
    }
    return out;
}
function networks() {
    let list = fetch('network.interface','dump')?.interface;
    if (type(list) != 'array') unavailable();
    return map(list,(item)=>{
        let addresses = [], gateways = [];
        for (let a in [...(item['ipv4-address'] ?? []), ...(item['ipv6-address'] ?? []),
                       ...map(item['ipv6-prefix-assignment'] ?? [],(p)=>p['local-address'])])
            if (a?.address && a.mask != null) push(addresses,a.address+'/'+a.mask);
        for (let r in item.route ?? [])
            if (!r.mask && r.nexthop) push(gateways,r.nexthop);
        return {
            name:item.interface, protocol:item.proto, device:item.l3_device || item.device,
            lowerDevice:item.device, up:item.up, pending:item.pending, uptime:item.uptime,
            addresses:uniq(addresses), dns:item['dns-server'] ?? [], gateways:uniq(gateways)
        };
    });
}
function cpu() {
    const first = split(fs.readfile('/proc/stat', 512) ?? '', '\n')[0];
    return map(slice(split(first, /\s+/),1,9), (v)=>int(v));
}
function counters() {
    let out = {};
    for (let line in lines(fs.readfile('/proc/net/dev'))) {
        let m = match(line, /^\s*([^: ]+):\s*(.*)/);
        if (m) {
            let cols = split(m[2],/\s+/);
            out[m[1]]=[int(cols[0]),int(cols[8])];
        }
    }
    return out;
}
function wifi_status(config, leases, neighbors) {
    let radios = {}, networks = {}, states = {}, stations = [], associations = false;
    let live = fetch('network.wireless','status') ?? {};
    for (let item in config) {
        if (item.type == 'wifi-device') radios[item.id] = {...item};
        if (item.type == 'wifi-iface') networks[item.id] = {...item};
    }
    for (let id,radio in live) {
        radios[id] = {...(radios[id] ?? {}), id, ...select(radio,'up pending disabled')};
        for (let w in radio.interfaces ?? []) {
            if (!w.section) continue;
            networks[w.section] ??= {id:w.section, device:id, ...select(w.config,'ssid mode encryption network disabled')};
            states[w.section] = w.ifname;
        }
    }
    for (let id, w in networks) {
        let r = radios[w.device] ?? {};
        let dev = states[id], info = dev ? fetch('iwinfo','info',{device:dev}) : null;
        let peers = dev ? fetch('iwinfo','assoclist',{device:dev})?.results : null;
        w.disabled = w.disabled == '1' || w.disabled === true;
        w.radioDisabled = r.disabled === true || r.disabled == '1';
        w.ifname = dev;
        w.up = w.disabled || w.radioDisabled ? false :
            (w.mode == 'sta' && peers != null ? length(peers)>0 : (w.device in live ? !!dev : null));
        w.security = select(info?.encryption,'enabled wpa authentication ciphers');
        for (let k,v in select(info,'channel frequency bitrate bssid signal noise htmode')) w[k]=v;
        for (let k,v in select(info,'channel frequency hwmodes htmode country')) r[k]=v;
        if (info?.hardware?.name) r.hardware = info.hardware.name;
        if (w.mode == 'sta' || peers == null) continue;
        associations=true;
        for (let peer in peers) {
            if (!peer.mac) continue;
            let addresses=[], host;
            for (let entry in [...leases,...neighbors])
                if (lc(entry.mac) == lc(peer.mac)) {
                    push(addresses,entry.ip);
                    if (entry.name && entry.name != '*') host=entry.name;
                }
            push(stations, {
                wifi:id, mac:peer.mac, addresses:uniq(addresses), host,
                ...select(peer,'signal noise connected_time'),
                rx:select(peer.rx,'rate mhz mcs nss ht vht he eht'),
                tx:select(peer.tx,'rate mhz mcs nss ht vht he eht')
            });
        }
    }
    return {wifi:values(networks),radios:values(radios),stations:associations?stations:null};
}
function status() {
    let network = networks(), cfg=configs(), info=fetch('system','info') ?? {};
    let board=select(fetch('system','board'),'model hostname kernel release');
    let leases=[], neighbors=[];
    for (let line in lines(fs.readfile('/tmp/dhcp.leases'))) {
        let f = split(line,/\s+/);
        if (length(f)>=4) push(leases,{expires:int(f[0]),mac:f[1],ip:f[2],name:f[3]});
    }
    for (let line in lines(run('ip neigh show'))) {
        let m=match(line,/^(\S+) dev (\S+) .*lladdr ([0-9a-fA-F:]{17}) .*(REACHABLE|STALE|DELAY|PROBE|PERMANENT)$/);
        if (m) push(neighbors,{ip:m[1],device:m[2],mac:m[3],state:m[4]});
    }
    let wireless=wifi_status(cfg.wireless,leases,neighbors);
    let ports=[], devices=fetch('network.device','status') ?? {};
    for (let name,p in devices) {
        let kind=p.devtype || p.type;
        if (kind=='dsa') kind='ethernet';
        if (p.wireless || index(map(wireless.wifi,w=>w.ifname), name)>=0) kind='wireless';
        push(ports,{name,kind,mac:p.macaddr,members:p['bridge-members'] ?? [],
            ...select(p,'up carrier type speed mtu conduit'),
            statistics:select(p.statistics,'rx_bytes tx_bytes rx_packets tx_packets')});
    }
    let disk=match(run('df -kP /'),/(\d+)%\s+\/$/);
    for (let n in network) {
        let dev=uci.get('network',n.name,'device');
        n.device ??= dev;
        n.lowerDevice ??= dev;
        n.protocol ??= uci.get('network',n.name,'proto');
    }
    return {
        board, interfaces:network, ports, leases, neighbors, configs:cfg, ...wireless,
        storage:disk?int(disk[1]):null, cpu:cpu(), counters:counters(),
        routes:{'4':lines(run('ip -4 route show')),'6':lines(run('ip -6 route show'))},
        uptime:info.uptime, memory:info.memory, sampledAt:time(), demo:false, writes:true, reservations:true
    };
}
