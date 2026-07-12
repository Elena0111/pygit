
import argparse, collections, difflib, enum, hashlib, operator, os, stat
import struct, sys, time, urllib.request, zlib

IndexEntry = collections.namedtuple('IndexEntry', [
        'ctime_s', 'ctime_n', 'mtime_s', 'mtime_n', 'dev', 'ino', 'mode', 'uid',
        'gid', 'size', 'sha1', 'flags', 'path',
])


#supports a single linear branch





def read_file(self, path):
    with open(path, 'rb') as f:
        return f.read()

def write_file(self, path, data):
    """Write data bytes to file at given path."""
    with open(path, 'wb') as f:
        f.write(data)

def init(self):
    os.mkdir(self.repo)
    os.mkdir(os.path.join(self.repo, '.git'))
    for name in ['objects', 'refs', 'refs/heads']:
         os.mkdir(os.path.join(self.repo, '.git', name))
    self.write_file(os.path.join(self.repo, '.git', 'HEAD'), b'ref: refs/heads/master')
    print('initialized empty repository: {}'.format(self.repo))

def hash_object(self, data, obj_type, write=True):
    header = '{} {}'.format(obj_type, len(data)).encode()
    full_data = header + b'\x00'+data
    sha1=hashlib.sha1(full_data).hexdigest()
    if write:
        path=os.path.join('.git', 'objects', sha1[:2], sha1[2:])
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            self.write_file(path, zlib.compress(full_data))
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
    for entry in self.read_index():
        assert '/' not in entry.path, \
            'currently only supports a single, top-level directory'
        mode_path='{:o} {}'.format(entry.mode, entry.path).encode()
        tree_entry=mode_path+b'\x00'+entry.sha1
        tree_entries.append(tree_entry)
    return self.hash_object(b''.join(tree_entries),'tree')
        
def commit(self, message, author):
    tree=self.write_tree()
    parent=self.get_local_master_hash()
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
    sha1=self.hash_object(data, 'commit')
    master_path=os.path.join('.git','refs','heads', 'master')
    self.write_file(master_path,(sha1+'\n').encode())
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

def build_lines_data(self, lines):
    """Converts into pk_lines to send to server"""
    result=[]
    for line in lines:
        # 4 byte di prefisso e un new line
        result.append('{:04x}'.format(len(line)+5).encode())
        result.append(line)
        result.append(b'\n')
    result.append(b'0000')
    return b''.join(result)

def http_request(self, url, username, password, data=None):
    """Make an authenticated HTTP request to given URL (GET by default,
    POST if "data" is not None).
    """
    password_manager=urllib.request.HTTPPasswordMgrWithDefaultRealm()
    password_manager.add_password(None,url,username, password)
    auth_handler=urllib.request.HTTPBasicAuthHandler(password_manager)
    opener = urllib.request.build_opener(auth_handler)
    f=opener.open(url,data=data)
    return f.read()

def get_remote_master_hash(self, git_url, username, password):
    """Get commit hash that the remote master branch currently points to, return SHA-1 hex string or
    None if no remote commits.
    """
    #Special endpoint, tells what branches it currently has
    url = git_url + '/info/refs?service=git-receive-pack'
    response = self.http_request(url, username, password)
    #It parses Git's pkt-line format
    lines = self.extract_lines(response)
    #The protocol always starts with:
    assert lines[0] == b'# service=git-receive-pack\n'
    assert lines[1] == b''
    #It means the remote repository is empty
    if lines[2][:40] == b'0' * 40:
        return None
        
    master_sha1, master_ref = lines[2].split(b'\x00')[0].split()
    assert master_ref == b'refs/heads/master'
    assert len(master_sha1) == 40
    return master_sha1.decode()

def find_object(sha1_prefix):
    """Find object with given SHA-1 prefix and return path to object, or raise ValueError if there are no objects or multiple objects
    with this prefix.
        """
    #the first 2 characters determine the directory
    if len(sha1_prefix) < 2:
        raise ValueError('hash prefix must be 2 or more characters')
    obj_dir = os.path.join('.git', 'objects', sha1_prefix[:2])
    #the remaining part of the prefix
    rest = sha1_prefix[2:]
    objects = []
    for name in os.listdir(obj_dir):
        if name.startswith(rest):
            objects.append(name)
    if not objects:
        raise ValueError('object {!r} not found'.format(sha1_prefix))
    if len(objects) >= 2:
        raise ValueError('multiple objects ({}) with prefix {!r}'.format(
                len(objects), sha1_prefix))
    return os.path.join(obj_dir, objects[0])

    def read_object(sha1_prefix):
        """Read object with given SHA-1 prefix and return tuple of
        (object_type, data_bytes), or raise ValueError if not found.
        """
        path = self.find_object(sha1_prefix)
        #git objects are compressed
        full_data = zlib.decompress(self.read_file(path))
        #git separates the header and the content with a null byte
        nul_index = full_data.index(b'\x00')
        header = full_data[:nul_index]
        #the header contains type and size
        obj_type, size_str = header.decode().split()
        size = int(size_str)
        data = full_data[nul_index + 1:]
        assert size == len(data), 'expected size {}, got {} bytes'.format(
                size, len(data))
        return (obj_type, data)


    def read_tree(self, sha1=None, data=None):
        """Read tree object with given SHA-1 (hex string) or data, and return list
        of (mode, path, sha1) tuples.
        """
        if sha1 is not None:
            obj_type, data = self.read_object(sha1)
            #verifies it is a tree
            assert obj_type == 'tree'
        elif data is None:
            raise TypeError('must specify "sha1" or "data"')
        i = 0
        entries = []
        for _ in range(1000):
            #finds the null separator
            end = data.find(b'\x00', i)
            #returns -1 if it cannot find the null byte
            if end == -1:
                break
            #the bytes before the null byte are converted into strings and separated
            mode_str, path = data[i:end].decode().split()
            #converts file modes from octal to decimal
            mode = int(mode_str, 8)
            #after the null byte there is the sha-1 hash, which is 20 bytes
            digest = data[end + 1:end + 21]
            #git displays sha in hexadecimal
            entries.append((mode, path, digest.hex()))
            i = end + 1 + 20
        return entries

    def find_tree_objects(self, tree_sha1):
        """Return set of SHA-1 hashes of all objects in this tree
        (recursively), including the hash of the tree itself.
        """
        #the hash of the tree itself must be included
        objects = {tree_sha1}
        for mode, _, child_sha1 in self.read_tree(sha1=tree_sha1):
            #if mode is a directory
            if stat.S_ISDIR(mode):
                objects.update(self.find_tree_objects(child_sha1))
            else:
                objects.add(child_sha1)
        return objects

    def find_commit_objects(self, commit_sha1):
        """Return set of SHA-1 hashes of all objects in this commit
        (recursively), its tree, its parents, and the hash of the commit
        itself.
        """
        objects = {commit_sha1}
        #returns object type and content
        obj_type, commit = self.read_object(commit_sha1)
        assert obj_type == 'commit'
        lines = commit.decode().splitlines()
        tree = None
        for line in lines:
            if line.startswith('tree '):
                tree = line[5:45]
                break
        objects.update(self.find_tree_objects(tree))
        #the hash starts from index 7
        parents = (l[7:47] for l in lines if l.startswith('parent '))
        
        for parent in parents:
            objects.update(self.find_commit_objects(parent))
        return objects

    def commit(message, author=None):
        """Commit the current state of the index to master with given message.
        Return hash of commit object.
            """
        tree = self.write_tree()
        parent = self.get_local_master_hash()
        if author is None:
            author = '{} <{}>'.format(
                    os.environ['GIT_AUTHOR_NAME'], os.environ['GIT_AUTHOR_EMAIL'])
        timestamp = int(time.mktime(time.localtime()))
        utc_offset = -time.timezone
        author_time = '{} {}{:02}{:02}'.format(
                timestamp,
                '+' if utc_offset > 0 else '-',
                abs(utc_offset) // 3600,
                (abs(utc_offset) // 60) % 60)
        lines = ['tree ' + tree]
        if parent:
            lines.append('parent ' + parent)
        lines.append('author {} {}'.format(author, author_time))
        lines.append('committer {} {}'.format(author, author_time))
        lines.append('')
        lines.append(message)
        lines.append('')
        data = '\n'.join(lines).encode()
        sha1 = self.hash_object(data, 'commit')
        master_path = os.path.join('.git', 'refs', 'heads', 'master')
        self.write_file(master_path, (sha1 + '\n').encode())
        print('committed to master: {:7}'.format(sha1))
        return sha1