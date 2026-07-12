
import argparse, collections, difflib, enum, hashlib, operator, os, stat
import struct, sys, time, urllib.request, zlib

#supports a single linear branch

def read_file(path):
    with open(path, 'rb') as f:
        return f.read()

def write_file(path, data):
    """Write data bytes to file at given path."""
    with open(path, 'wb') as f:
        f.write(data)

def init(repo):
    os.mkdir(repo)
    os.mkdir(os.path.join(repo, '.git'))
    for name in ['objects', 'refs', 'refs/heads']:
        os.mkdir(os.path.join(repo, '.git', name))
    write_file(os.path.join(repo, '.git', 'HEAD'), b'ref: refs/heads/master')
    print('initialized empty repository: {}'.format(repo))

def hash_object(data, obj_type, write=True):
    header = '{} {}'.format(obj_type, len(data)).encode()
    full_data = header + b'\x00'+data
    sha1=hashlib.sha1(full_data).hexdigest()
    if write:
        path=os.path.join('.git', 'objects', sha1[:2], sha1[2:])
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            write_file(path, zlib.compress(full_data))
    return sha1

def read_index():
    try:
        data=read_file(os.path.join('.git', 'index'))
    except FileNotFoundError:
        return []
    digest = hashlib.sha1(data[:-20]).digest()
    assert digest == data[-20:], 'invalid index checksum'
    signature, version, num_entries = struct.unpack('!4sLL', data[:12])
    assert signature == b'DIRC', \
            'invalid index signature {}'.format(signature)
    assert version == 2, 'unknown index version {}'.format(version)
    entry_data = data[12:-20]
    entries = []
    i = 0
    while i + 62 < len(entry_data):
        fields_end = i + 62
        fields = struct.unpack('!LLLLLLLLLL20sH',
                               entry_data[i:fields_end])
        path_end = entry_data.index(b'\x00', fields_end)
        path = entry_data[fields_end:path_end]
        entry = IndexEntry(*(fields + (path.decode(),)))
        entries.append(entry)
        entry_len = ((62 + len(path) + 8) // 8) * 8
        i += entry_len
    assert len(entries) == num_entries
    return entries

def write_tree():
    tree_entries = []
    for entry in read_index():
        assert '/' not in entry.path, \
            'currently only supports a single, top-level directory'
        mode_path='{:o} {}'.format(entry.mode, entry.path).encode()
        tree_entry=mode_path+b'\x00'+entry.sha1
        tree_entries.append(tree_entry)
    return hash_object(b''.join(tree_entries),'tree')
    
def commit(message, author):
    tree=write_tree()
    parent=get_local_master_hash()
    timestamp=int(time.mktime(time.localtime()))
    utc_offset=-time.timezone
    author_time='{} {}{:02}{:02}'.format(
        timestamp,
        '+' if utc_offset > 0 else '-',
        abs(utc_offset) // 3600,
        (abs(utc_offset) // 60 ) % 60)
    lines = [ 'tree' + tree]
    if parent:
        lines.append('parent'+parent)
    lines.append('author {} {}'.format(author, author_time))
    lines.append('committer {} {}'.format(author,author_time))
    lines.append('')
    lines.append(message)
    lines.append('')
    data='\n'.join(lines).encode()
    sha1=hash_object(data, 'commit')
    master_path=os.path.join('.git','refs','heads', 'master')
    write_file(master_path,(sha1+'\n').encode())
    print('committed to master: {:7}'.format(sha1))
    return sha1

def extract_lines(data):
    """Converts pkt-lines from the server data to a list of lines"""
    lines=[]
    i=0
    for _ in range(1000):
        line_length=int(data[i:i+4],16)
        line=data[i+4:i+line_length]
        lines.append(line)
        if line_length == 0:
            i += 4
        else:
            i += line_length
        if i >= len(data):
            break
    return lines

def build_lines_data(lines):
    """Converts into pk_lines to send to server"""
    result=[]
    for line in lines:
        # 4 byte di prefisso e un new line
        result.append('{:04x}'.format(len(line)+5).encode())
        result.append(line)
        result.append(b'\n')
    result.append(b'0000')
    return b''.join(result)

def http_request(url, username, password, data=None):
    """Make an authenticated HTTP request to given URL (GET by default,
    POST if "data" is not None).
    """
    password_manager=urllib.request.HTTPPasswordMgrWithDefaultRealm()
    password_manager.add_password(None,url,username, password)
    auth_handler=urllib.request.HTTPBasicAuthHandler(password_manager)
    opener = urllib.request.build_opener(auth_handler)
    f=opener.open(url,data=data)
    return f.read()

def get_remote_master_hash(git_url, username, password):
    """Get commit hash of remote master branch, return SHA-1 hex string or
    None if no remote commits.
    """
    url = git_url + '/info/refs?service=git-receive-pack'
    response = http_request(url, username, password)
    lines = extract_lines(response)
    assert lines[0] == b'# service=git-receive-pack\n'
    assert lines[1] == b''
    if lines[2][:40] == b'0' * 40:
        return None
    master_sha1, master_ref = lines[2].split(b'\x00')[0].split()
    assert master_ref == b'refs/heads/master'
    assert len(master_sha1) == 40
    return master_sha1.decode()