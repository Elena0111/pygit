# Controller.py

from Model import GitModel


class GitController:


    def __init__(self):

        self.model = GitModel()



    def init_repository(self, path):

        self.model.repo = path
        self.model.git = path + "/.git"

        self.model.init()

        return path



    def commit(
        self,
        message,
        author,
        tree_entries
    ):

        tree = self.model.write_tree(
            tree_entries
        )


        parent = None


        commit = self.model.create_commit(
            tree,
            message,
            author,
            parent
        )


        return commit