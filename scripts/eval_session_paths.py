"""Identity of a recorded evaluation's project, also used before creating a new output."""
import os


def identity(path):
    """A real file/directory and a hard link to it are the same source."""
    try:
        st = os.stat(path)
    except OSError:
        return ('path', os.path.realpath(path))
    return ('file', st.st_dev, st.st_ino)


def output_path(folder, case, index):
    return os.path.join(folder, '%s-%d' % (os.path.basename(os.path.normpath(case)), index))


def project_identity(folder, row):
    return identity(os.path.join(output_path(folder, row['case'], row['run']), 'project'))
