import * as fs from 'fs';
import { connect, error } from 'ubus';
import { cursor } from 'uci';

const policies = {
    network: {
        interface: 'proto device ipaddr ip6addr netmask gateway ip6gw dns username password',
        route: 'interface target gateway netmask metric',
        route6: 'interface target gateway metric',
    },
    wireless: { 'wifi-iface': 'ssid key disabled' },
    dhcp: { host: 'name mac ip', dhcp: 'start limit leasetime ignore', dnsmasq: 'server' },
    firewall: { redirect: 'name src dest proto src_dport dest_ip dest_port enabled target family' },
};
const readable = {
    network: 'proto device ipaddr ip6addr netmask gateway ip6gw dns interface target metric',
    wireless: 'mode encryption disabled ssid device',
    dhcp: 'start limit leasetime ignore server name mac ip',
    firewall: 'name src dest proto src_dport dest_ip dest_port enabled target family',
};
const directory = '/tmp/lanternwrt-rpc';
const config = cursor();
const bus = connect();

function reject() { exit(2); }
function call(object, method, values) {
    const result = bus.call(object, method, values);
    if (error(true))
        reject();
    return result ?? {};
}
function token_ok(token) {
    return type(token) == 'string' && match(token, /^[a-f0-9]{32}$/);
}
function section_ok(section) {
    return type(section) == 'string' && match(section, /^[A-Za-z0-9_]{1,64}$/);
}
function filtered(package, section) {
    const row = { '.type': section['.type'] };
    for (let field in split(readable[package], ' '))
        if (field in section)
            row[field] = section[field];
    return row;
}

const input = fs.open('/dev/stdin', 'r');
const line = input.read(8193);
if (!line || length(line) > 8192)
    reject();
const request = json(line);
const data = request?.payload;
if (!bus || type(data) != 'object')
    reject();
const method = request.method;
const package = data.config;
const known_package = type(package) == 'string' && (package in policies);
const token = data.ubus_rpc_session;
const file = token_ok(token) ? directory + '/' + token : null;
const stored = file && fs.readfile(file);
const own = stored ? split(stored, ' ') : [];
const valid = length(own) == 2 && int(own[0]) > time();
const auth = { ubus_rpc_session: token };
let response = {};

if (request.object == 'session' && method == 'create') {
    fs.mkdir(directory, 0700);
    let active = 0;
    for (let name in fs.lsdir(directory) ?? []) {
        if (!token_ok(name))
            continue;
        const path = directory + '/' + name;
        const entry = fs.readfile(path);
        if (!entry || int(split(entry, ' ')[0]) <= time())
            fs.unlink(path);
        else
            active++;
    }
    if (active >= 8)
        reject();
    response = call('session', 'create', { timeout: 180 });
    if (!token_ok(response.ubus_rpc_session) ||
        !fs.writefile(directory + '/' + response.ubus_rpc_session, (time() + 180) + ' -'))
        reject();
} else if (request.object == 'session' && method == 'destroy' && valid) {
    response = call('session', 'destroy', auth);
    fs.unlink(file);
} else if (request.object == 'session' && method == 'grant' && valid && own[1] == '-') {
    const name = data.objects?.[0]?.[0];
    if (!(type(name) == 'string' && name in policies))
        reject();
    response = call('session', 'grant', {
        ...auth, scope: 'uci', objects: [[name, 'read'], [name, 'write']],
    });
    if (!fs.writefile(file, own[0] + ' ' + name))
        reject();
} else if (request.object == 'uci' && method == 'get' && known_package) {
    const values = {};
    if (data.section != null) {
        if (!section_ok(data.section))
            reject();
        const found = config.get_all(package, data.section);
        if (!found)
            reject();
        response = { values: filtered(package, found) };
    } else {
        config.foreach(package, null, (section) => {
            values[section['.name']] = filtered(package, section);
        });
        response = { values };
    }
} else {
    if (request.object != 'uci' || !valid || !(own[1] in policies))
        reject();
    if (method == 'apply') {
        response = call('uci', 'apply', { ...auth, rollback: true, timeout: 60 });
    } else if (method == 'confirm' || method == 'rollback') {
        response = call('uci', method, auth);
        fs.unlink(file);
    } else {
        if (package != own[1])
            reject();
        const args = { ...auth, config: package };
        if (method == 'changes') {
            const result = call('uci', method, args);
            response = { changes: length(result.changes ?? []) ? [true] : [] };
        } else {
            const adding = method == 'add';
            const section = adding ? data.name : data.section;
            if (!section_ok(section))
                reject();
            const current = config.get_all(package, section);
            const kind = adding ? data.type : current?.['.type'];
            const allowed = policies[package][kind];
            const creatable = kind == 'host' || kind == 'route' || kind == 'route6' || kind == 'redirect';
            if (!allowed || (adding && (!creatable || current || !match(section, /^lantern_[a-f0-9]{12}$/))) ||
                (package == 'wireless' && current?.mode != 'ap') ||
                (kind == 'redirect' && !adding && current?.target != 'DNAT'))
                reject();
            const keys_allowed = split(allowed, ' ');
            if (adding || method == 'set') {
                if (type(data.values) != 'object' || !length(keys(data.values)))
                    reject();
                for (let key in keys(data.values)) {
                    if (index(keys_allowed, key) < 0)
                        reject();
                    const raw = data.values[key];
                    for (let value in type(raw) == 'array' ? raw : [raw]) {
                        if (type(value) != 'string' || length(value) > 2048 || match(value, /[[:cntrl:]]/))
                            reject();
                        if (kind == 'host' && ((key == 'ip' && !match(value, /^[0-9.]+$/)) ||
                            (key == 'name' && !match(value, /^[a-zA-Z0-9-]{1,63}$/)) ||
                            (key == 'mac' && !match(value, /^([a-fA-F0-9]{2}:){5}[a-fA-F0-9]{2}$/))))
                            reject();
                        if (kind == 'interface' && key == 'proto' && index(['static', 'dhcp', 'dhcpv6', 'pppoe'], value) < 0)
                            reject();
                        if (kind == 'interface' && key == 'device' && !match(value, /^[A-Za-z0-9_@.:\-]{1,64}$/))
                            reject();
                        if (index(['ipaddr', 'ip6addr', 'netmask', 'gateway', 'ip6gw', 'dns', 'server', 'dest_ip', 'target'], key) >= 0 &&
                            !(key == 'target' && kind == 'redirect') && !match(value, /^[A-Fa-f0-9.:\/]+$/))
                            reject();
                    }
                }
                if (kind == 'redirect' && ((data.values.target && data.values.target != 'DNAT') ||
                    (data.values.family && data.values.family != 'ipv4') || (adding && data.values.target != 'DNAT')))
                    reject();
                response = call('uci', method, adding
                    ? { ...args, name: section, type: kind, values: data.values }
                    : { ...args, section, values: data.values });
            } else if (method == 'delete') {
                if (type(data.options) == 'array' && length(data.options)) {
                    for (let key in data.options)
                        if (index(keys_allowed, key) < 0)
                            reject();
                    response = call('uci', method, { ...args, section, options: data.options });
                } else if (creatable) {
                    response = call('uci', method, { ...args, section });
                } else {
                    reject();
                }
            } else {
                reject();
            }
        }
    }
}
printf('%J\n', response);
