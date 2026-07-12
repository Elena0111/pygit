# View.py


class GitView:


    def show_init(self, repo):

        print(
            f"Initialized empty repository: {repo}"
        )


    def show_commit(self, sha1):

        print(
            f"Committed: {sha1[:7]}"
        )


    def show_error(self, error):

        print(
            f"Error: {error}"
        )